"""M9: draft TR-YOKMevzuat-QA items generated from articles with the local LLM.

Every generated item has `dogrulandi: false`. Drafts must NOT be reported as results until two
annotators have labelled them (eval/labeling.py). Generation is resumable: items already in the
output file are skipped.
"""

from __future__ import annotations

import json
import logging
import random
import re
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from mevzuatai.core.interfaces import ChatMessage, LLMProvider
from mevzuatai.core.models import Article, EdgeType, ParsedDocument
from mevzuatai.graph.store import InMemoryGraphStore
from mevzuatai.parse.structure import strip_notes

log = logging.getLogger(__name__)

GEN_SYSTEM = """Sen bir üniversite öğrencisi gibi soru soran ve mevzuata dayalı cevap yazan bir veri seti hazırlayıcısısın.
Verilen madde metnine dayanarak bir ÖĞRENCİNİN gerçekten sorabileceği doğal bir soru ve yalnızca maddeye dayanan kısa bir cevap yaz.
Soruda madde numarası veya belge adı GEÇMESİN; öğrenci dilinde olsun. Cevapta maddede olmayan bilgi OLMASIN.
Sadece JSON döndür: {"soru": "...", "beklenen_cevap": "...", "zorluk": "kolay|orta|zor"}"""

MULTI_SYSTEM = """Sen bir veri seti hazırlayıcısısın. Verilen İKİ madde birlikte okunduğunda cevaplanabilen, bir öğrencinin sorabileceği tek bir soru ve kısa cevap yaz.
Cevap her iki maddeye de dayanmalı. Soruda madde numarası veya belge adı geçmesin.
Sadece JSON döndür: {"soru": "...", "beklenen_cevap": "...", "zorluk": "orta|zor"}"""

# Topics that university/faculty-specific documents (layer 3-4, not yet in the corpus) or no
# legislation at all would cover; used for the "cevapsiz" subset.
UNANSWERABLE_TOPICS = [
    "yemekhane yemek ücreti", "yurt başvuru tarihleri", "kütüphane çalışma saatleri", "kampüs servis saatleri",
    "öğrenci kulübü kurma prosedürü", "spor salonu üyeliği", "öğrenci kimlik kartı kaybı", "e-posta şifresi sıfırlama",
    "fakültenin bütünleme sınav tarihleri", "ders programının ilan tarihi", "otopark ücreti", "sağlık merkezinin telefon numarası",
    "mezuniyet töreni tarihi", "kantin fiyatları", "wifi bağlantısı", "danışman hocanın ofis saatleri",
    "Erasmus hibe miktarı", "staj sigortası başvuru formu nereden alınır", "transkript için ödenecek ücret", "öğrenci belgesi e-devletten alınır mı",
    "kampüste evcil hayvan", "laboratuvar önlüğü zorunluluğu", "ders kaydında danışman onayı saat kaçta kapanır", "kayıt yenileme haftasının tarihleri",
    "burs başvurusu için gelir belgesi", "yaz okulu ders ücreti", "akademik takvim", "final sınavı programı", "üniversitenin kütüphane ceza ücreti",
    "kampüs içinde fotoğraf çekme izni", "öğrenci temsilcisi seçim tarihi", "bölüm sekreterliğinin e-posta adresi", "yabancı dil muafiyet sınavının yeri",
    "mezuniyet fotoğrafı", "bilgisayar laboratuvarı açılış saati", "öğrenci işleri telefon numarası", "rektörlük binasının adresi",
    "kayıp eşya bürosu", "kampüs güvenliği numarası", "psikolojik danışmanlık randevusu", "ders notlarının sisteme girilme tarihi",
    "fakülte dekanının adı", "üniversitenin sıralaması", "en popüler bölüm", "kampüse ulaşım", "yurt yemek saatleri",
    "öğrenci indirimi olan kafeler", "dönem sonu tatil tarihleri", "bölüm başkanının e-postası", "sınav salonu listesi", "kampüs kartına para yükleme",
]  # fmt: skip

UNANSWERABLE_ANGLES = [
    "ne zaman", "nereden veya nasıl başvurulur", "ücreti ne kadar", "kime sorulmalı",
    "hangi belge gerekir", "nerede yapılır",
]  # fmt: skip

# Prompt scaffolding that must never appear in a generated question.
LEAK_RE = re.compile(r"varyasyon|sorunun odağı|\bkonu:", re.I)

UNANSWERABLE_SYSTEM = """Bir üniversite öğrencisinin aşağıdaki konu hakkında sorabileceği doğal, tek cümlelik bir soru yaz.
Soru genel mevzuatla (kanun, YÖK yönetmeliği) değil, üniversiteye veya günlük kampüs hayatına özgü bir bilgi istesin.
Sadece JSON döndür: {"soru": "..."}"""


def _json(text: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(0))
        return d if isinstance(d, dict) else {}
    except json.JSONDecodeError:
        return {}


def _article_block(doc: ParsedDocument, a: Article, max_chars: int = 1800) -> str:
    text = strip_notes(a.text)[:max_chars]
    return f"{doc.document.short_name}, md. {a.display_number}{' – ' + a.title if a.title else ''}\n{text}"


def eligible_articles(docs: list[ParsedDocument]) -> list[tuple[ParsedDocument, Article]]:
    """Articles with enough substantive text (skip purpose/scope/enforcement boilerplate)."""
    skip_titles = re.compile(
        r"^(amaç|kapsam|dayanak|tanımlar|yürürlük|yürütme|yürürlükten kaldırılan)", re.I
    )
    out = []
    for d in docs:
        for a in d.articles:
            body = strip_notes(a.text)
            if a.repealed or len(body) < 200 or (a.title and skip_titles.match(a.title)):
                continue
            if a.number.startswith("X"):  # provisions of amending laws
                continue
            out.append((d, a))
    return out


class DraftGenerator:
    def __init__(
        self, llm: LLMProvider, docs: list[ParsedDocument], graph: InMemoryGraphStore, seed: int = 7
    ) -> None:
        self.llm, self.docs, self.graph = llm, docs, graph
        self.rng = random.Random(seed)
        self.by_id = {a.id: (d, a) for d in docs for a in d.articles}
        # Source sets already in the output file. Resumed runs must not ask about the same
        # article (or pair) again: the seeded shuffle restarts from the same order.
        self.used: set[tuple[str, ...]] = set()  # (kind, *sorted source ids)

    def _fresh(self, kind: str, *ids: str) -> bool:
        return (kind, *sorted(ids)) not in self.used

    def _ask(self, system: str, user: str) -> dict[str, Any]:
        raw = self.llm.complete([ChatMessage("system", system), ChatMessage("user", user)], temperature=0.3,
                                max_tokens=400, json_mode=True)  # fmt: skip
        return _json(raw)

    def single(self, n: int) -> Iterator[dict[str, Any]]:
        arts = eligible_articles(self.docs)
        self.rng.shuffle(arts)
        arts = [(d, a) for d, a in arts if self._fresh("tek_madde", a.id)]
        for d, a in arts[:n]:
            j = self._ask(GEN_SYSTEM, f"MADDE:\n{_article_block(d, a)}")
            if j.get("soru") and j.get("beklenen_cevap"):
                yield self._item("tek_madde", j, [a.id])

    def multi(self, n: int) -> Iterator[dict[str, Any]]:
        pairs = []
        for e in self.graph.all_edges():
            if e.edge_type not in (EdgeType.ATIF_YAPAR, EdgeType.DAYANAGIDIR) or not e.target:
                continue
            if e.source in self.by_id and e.target in self.by_id and e.source != e.target:
                pairs.append((e.source, e.target))
        pairs = list(dict.fromkeys(pairs))
        self.rng.shuffle(pairs)
        pairs = [(s, t) for s, t in pairs if self._fresh("cok_madde", s, t)]
        for s, t in pairs[:n]:
            (d1, a1), (d2, a2) = self.by_id[s], self.by_id[t]
            j = self._ask(
                MULTI_SYSTEM,
                f"MADDE 1:\n{_article_block(d1, a1, 1200)}\n\nMADDE 2:\n{_article_block(d2, a2, 1200)}",
            )
            if j.get("soru") and j.get("beklenen_cevap"):
                yield self._item("cok_madde", j, [s, t])

    def date_dependent(self, n: int) -> Iterator[dict[str, Any]]:
        """Articles amended after the document's effective date: ask with a reference date before
        and after the change. The expected behaviour (warning that the rule changed) is noted."""
        changed = [
            (d, a) for d, a in eligible_articles(self.docs)
            if a.valid_from and d.document.effective_date and a.valid_from > d.document.effective_date
        ]  # fmt: skip
        self.rng.shuffle(changed)
        changed = [(d, a) for d, a in changed if self._fresh("tarihe_bagli", a.id)]
        for d, a in changed[:n]:
            j = self._ask(GEN_SYSTEM, f"MADDE:\n{_article_block(d, a)}")
            if not (j.get("soru") and j.get("beklenen_cevap")):
                continue
            assert a.valid_from is not None
            before: date = a.valid_from - timedelta(days=365)
            ref = date(before.year, 9, 1)
            item = self._item("tarihe_bagli", j, [a.id])
            item["referans_tarihi"] = ref.isoformat()
            item["notlar"] = (
                f"Madde {a.valid_from.isoformat()} tarihinde değişmiş; referans tarihi değişiklikten önce. "
                "Beklenen davranış: güncel hükmü vermek ve 'giriş yılınızdan sonra değişti' uyarısı. "
                "Eski metin sistemde yok (D-009)."
            )
            yield item

    def unanswerable(self, n: int) -> Iterator[dict[str, Any]]:
        topics = list(UNANSWERABLE_TOPICS)
        self.rng.shuffle(topics)
        topics = (topics * (n // len(topics) + 1))[:n]
        for i, t in enumerate(topics):
            # Vary the question with a natural angle; a bare counter ("varyasyon 3") leaked
            # into generated questions, so no numbers are sent to the model.
            angle = UNANSWERABLE_ANGLES[i % len(UNANSWERABLE_ANGLES)]
            j = self._ask(UNANSWERABLE_SYSTEM, f"Konu: {t}\nSorunun odağı: {angle}")
            if j.get("soru") and not LEAK_RE.search(str(j["soru"])):
                yield {
                    "soru": j["soru"], "beklenen_cevap": "Mevzuatta bu konuda hüküm bulunamadı.",
                    "kaynak_maddeler": [], "zorluk": "kolay", "tip": "cevapsiz", "referans_tarihi": None,
                    "dogrulandi": False, "notlar": f"konu: {t}; katman 1-2 korpusunda karşılığı beklenmiyor",
                }  # fmt: skip

    def conflicting(self, n: int) -> Iterator[dict[str, Any]]:
        """Candidate pairs: a regulation/usul-esas article citing a law article on the same topic.
        Whether they really conflict is decided by annotators (AR-4 labelled set)."""
        pairs = []
        for e in self.graph.all_edges():
            if (
                e.edge_type != EdgeType.ATIF_YAPAR
                or not e.target
                or e.source not in self.by_id
                or e.target not in self.by_id
            ):
                continue
            (d1, _), (d2, _) = self.by_id[e.source], self.by_id[e.target]
            if d1.document.layer != d2.document.layer:
                pairs.append((e.source, e.target))
        pairs = list(dict.fromkeys(pairs))
        self.rng.shuffle(pairs)
        pairs = [(s, t) for s, t in pairs if self._fresh("celiskili", s, t)]
        for s, t in pairs[:n]:
            (d1, a1), (d2, a2) = self.by_id[s], self.by_id[t]
            j = self._ask(
                MULTI_SYSTEM,
                f"MADDE 1:\n{_article_block(d1, a1, 1200)}\n\nMADDE 2:\n{_article_block(d2, a2, 1200)}",
            )
            if j.get("soru") and j.get("beklenen_cevap"):
                item = self._item("celiskili", j, [t, s])
                item["notlar"] = (
                    "Aday çift (alt-üst norm, atıf bağlantılı). Gerçekten çelişip çelişmediği etiketleyicilerce belirlenecek."
                )
                yield item

    @staticmethod
    def _item(kind: str, j: dict[str, Any], arts: list[str]) -> dict[str, Any]:
        return {
            "soru": str(j["soru"]).strip(),
            "beklenen_cevap": str(j.get("beklenen_cevap", "")).strip(),
            "kaynak_maddeler": arts,
            "zorluk": j.get("zorluk") if j.get("zorluk") in ("kolay", "orta", "zor") else "orta",
            "tip": kind,
            "referans_tarihi": None,
            "dogrulandi": False,
            "notlar": "LLM ile üretilmiş taslak",
        }


def generate(gen: DraftGenerator, out: Path, plan: dict[str, int], llm_name: str) -> dict[str, int]:
    existing = [json.loads(x) for x in out.read_text("utf-8").splitlines()] if out.exists() else []
    counts = {k: sum(1 for e in existing if e["tip"] == k) for k in plan}
    seen = {e["soru"] for e in existing}
    gen.used = {(e["tip"], *sorted(e["kaynak_maddeler"])) for e in existing if e["kaynak_maddeler"]}
    # Ids continue after the highest existing one, so removing items never causes collisions.
    next_id = (
        max(
            (int(m.group(1)) for e in existing if (m := re.fullmatch(r"q-(\d+)", e.get("id", "")))),
            default=0,
        )
        + 1
    )
    fns = {"tek_madde": gen.single, "cok_madde": gen.multi, "tarihe_bagli": gen.date_dependent,
           "cevapsiz": gen.unanswerable, "celiskili": gen.conflicting}  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as f:
        for kind, target in plan.items():
            need = target - counts[kind]
            if need <= 0:
                continue
            # Ask for extra candidates: some generations fail to parse or duplicate.
            for item in fns[kind](int(need * 1.3) + 2):
                key = (kind, *sorted(item["kaynak_maddeler"]))
                if counts[kind] >= target or item["soru"] in seen or key in gen.used:
                    continue
                if item["kaynak_maddeler"]:
                    gen.used.add(key)
                counts[kind] += 1
                seen.add(item["soru"])
                item["id"] = f"q-{next_id:04d}"
                next_id += 1
                item["uretici"] = llm_name
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
                f.flush()
                log.info("%s %d/%d", kind, counts[kind], target)
    return counts
