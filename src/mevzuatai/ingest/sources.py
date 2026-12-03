"""Source configuration and discovery (official listing pages + mevzuat.gov.tr search)."""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from mevzuatai.core.models import LAYER_BY_TYPE, DocType
from mevzuatai.core.text import fold, normalize_ws, slugify, tr_title
from mevzuatai.ingest.http import PoliteClient

log = logging.getLogger(__name__)

MEVZUAT_BASE = "https://www.mevzuat.gov.tr"
SEARCH_URL = f"{MEVZUAT_BASE}/Anasayfa/MevzuatDatatable"

_KOD_RE = re.compile(r"(?:MevzuatKod=|MevzuatMetin/(?:[a-z]+/)?)(\d+)\.(\d+)\.(\d+)", re.I)


@dataclass(frozen=True)
class MevzuatKey:
    tur: int
    tertip: int
    no: int

    @property
    def doc_id(self) -> str:
        return f"mvz-{self.tur}-{self.tertip}-{self.no}"

    @property
    def detail_url(self) -> str:
        return (
            f"{MEVZUAT_BASE}/mevzuat?MevzuatNo={self.no}"
            f"&MevzuatTur={self.tur}&MevzuatTertip={self.tertip}"
        )

    @property
    def iframe_url(self) -> str:
        return (
            f"{MEVZUAT_BASE}/anasayfa/MevzuatFihristDetayIframe?MevzuatTur={self.tur}"
            f"&MevzuatNo={self.no}&MevzuatTertip={self.tertip}"
        )


@dataclass
class Candidate:
    title: str
    url: str
    origin: str
    mevzuat: MevzuatKey | None = None
    doc_type: DocType | None = None
    short_name: str | None = None
    layer: int | None = None
    institution: str | None = None
    student_levels: list[str] = field(default_factory=list)
    explicit: bool = False
    meta: dict[str, str] = field(default_factory=dict)

    @property
    def doc_id(self) -> str:
        if self.mevzuat:
            return self.mevzuat.doc_id
        host = urlsplit(self.url).netloc.split(".")[0]
        return f"{host}-{slugify(self.title, 50)}"


def parse_mevzuat_key(url: str) -> MevzuatKey | None:
    m = _KOD_RE.search(url)
    if m:
        return MevzuatKey(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if "mevzuat.gov.tr" in url.lower():
        qs = {k.lower(): v for k, v in parse_qs(urlsplit(html_lib.unescape(url)).query).items()}
        try:
            return MevzuatKey(
                int(qs["mevzuattur"][0]), int(qs["mevzuattertip"][0]), int(qs["mevzuatno"][0])
            )
        except (KeyError, ValueError):
            return None
    return None


def infer_doc_type(title: str, rules: list[dict[str, str]], mevzuat_tur: int | None) -> DocType:
    t = fold(title)
    # The governing word of a Turkish title is at its end ("... Kanunun 58. Maddesine Göre ...
    # Yönetmelik"), so test rules against the last few words first.
    tail = " ".join(t.split()[-4:])
    for scope in (tail, t):
        for rule in rules:
            if rule["pattern"] in scope:
                return DocType(rule["doc_type"])
    if mevzuat_tur == 1:
        return DocType.KANUN
    if mevzuat_tur in (19, 20, 21):
        return DocType.CB_KARARI
    return DocType.YONETMELIK


def default_institution(doc_type: DocType) -> str:
    return {
        DocType.KANUN: "TBMM",
        DocType.CB_KARARI: "Cumhurbaşkanlığı",
    }.get(doc_type, "YÖK")


def is_relevant(title: str, mode: str, relevance: dict[str, list[str]]) -> tuple[bool, str]:
    t = fold(title)
    for kw in relevance.get("exclude_keywords", []):
        if kw in t:
            return False, f"öğrenci dışı konu (dışlama anahtar kelimesi: '{kw}')"
    if mode == "include_and_exclude" and not any(
        kw in t for kw in relevance.get("include_keywords", [])
    ):
        return False, "öğrenciyle ilgili anahtar kelime yok"
    return True, ""


def _is_document_link(url: str) -> bool:
    u = url.lower()
    return (
        (
            "mevzuat.gov.tr" in u
            and ("mevzuatkod=" in u or "mevzuatno=" in u or "/mevzuatmetin/" in u)
        )
        or any(
            p in u for p in ("/document/", "/documents/", "/documentfiles/", "resmigazete.gov.tr/")
        )
        or u.endswith((".pdf", ".docx", ".doc"))
    )


def discover_link_page(client: PoliteClient, url: str, origin: str) -> list[Candidate]:
    res = client.fetch(url, use_cache=False)
    soup = BeautifulSoup(res.content, "lxml")
    out: list[Candidate] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = urljoin(res.final_url, html_lib.unescape(str(a["href"])).strip())
        title = normalize_ws(a.get_text(" "))
        if not title or len(title) < 8 or href in seen or not _is_document_link(href):
            continue
        if title.lower().startswith(("pdf", "tıklayınız")):
            continue
        seen.add(href)
        out.append(Candidate(title=title, url=href, origin=origin, mevzuat=parse_mevzuat_key(href)))
    log.info("%s: %d belge bağlantısı bulundu", origin, len(out))
    return out


def search_mevzuat(client: PoliteClient, query: dict[str, Any], origin: str) -> list[Candidate]:
    out: list[Candidate] = []
    start, page = 0, 50
    must = [fold(x) for x in query.get("title_must", [])]
    while True:
        body = {
            "draw": 1,
            "start": start,
            "length": page,
            "parameters": {
                "MevzuatTur": query.get("mevzuat_tur", "Yonetmelik"),
                "YonetmelikMevzuatTur": query.get("yonetmelik_tur", "TumYonetmelik"),
                "AranacakIfade": query["ifade"],
                "TamCumle": "false",
                "AranacakYer": "Baslik",
                "MevzuatNo": "",
                "BaslangicTarihi": "",
                "BitisTarihi": "",
            },
        }
        res = client.fetch(
            SEARCH_URL,
            method="POST",
            json_body=body,
            headers={"X-Requested-With": "XMLHttpRequest", "Referer": MEVZUAT_BASE + "/"},
            use_cache=False,
        )
        data = json.loads(res.content) if res.content else {}
        rows = (data or {}).get("data") or []
        for row in rows:
            title = normalize_ws(re.sub(r"<[^>]+>", "", row.get("mevAdi", "")))
            if must and not all(m in fold(title) for m in must):
                continue
            key = MevzuatKey(
                int(row["mevzuatTur"]), int(row["mevzuatTertip"]), int(row["mevzuatNo"])
            )
            out.append(
                Candidate(
                    title=tr_title(title) if title.isupper() else title,
                    url=key.detail_url,
                    origin=f"{origin}:{query['ifade']}",
                    mevzuat=key,
                    meta={
                        "rg_tarih": row.get("resmiGazeteTarihi") or "",
                        "rg_sayi": row.get("resmiGazeteSayisi") or "",
                    },
                )
            )
        total = int((data or {}).get("recordsFiltered") or 0)
        start += page
        if start >= total or not rows:
            break
    log.info("%s '%s': %d aday", origin, query["ifade"], len(out))
    return out


def explicit_candidates(cfg: dict[str, Any]) -> list[Candidate]:
    out = []
    for item in cfg.get("explicit", []):
        m = item["mevzuat"]
        key = MevzuatKey(m["tur"], m["tertip"], m["numara"])
        out.append(
            Candidate(
                title=item["title"],
                url=key.detail_url,
                origin="explicit",
                mevzuat=key,
                doc_type=DocType(item["doc_type"]),
                short_name=item.get("short_name"),
                student_levels=item.get("student_levels", []),
                explicit=True,
            )
        )
    return out


@dataclass
class DiscoveryResult:
    selected: list[Candidate]
    rejected: list[tuple[Candidate, str]]
    errors: list[tuple[str, str]]


def discover(client: PoliteClient, cfg: dict[str, Any]) -> DiscoveryResult:
    relevance = cfg.get("relevance", {})
    rules = cfg.get("type_rules", [])
    selected: dict[str, Candidate] = {}
    rejected: dict[str, tuple[Candidate, str]] = {}
    errors: list[tuple[str, str]] = []

    def key_of(c: Candidate) -> str:
        return c.mevzuat.doc_id if c.mevzuat else c.url.split("#")[0]

    for c in explicit_candidates(cfg):
        selected[key_of(c)] = c

    for src in cfg.get("discovery", []):
        try:
            if src["kind"] == "link_page":
                found = discover_link_page(client, src["url"], src["name"])
            elif src["kind"] == "mevzuat_search":
                found = []
                for q in src.get("queries", []):
                    found.extend(search_mevzuat(client, q, src["name"]))
            else:
                raise ValueError(f"bilinmeyen keşif türü {src['kind']}")
        except Exception as e:  # keep going; report the failure
            log.error("Keşif başarısız %s: %s", src.get("name"), e)
            errors.append((src.get("name", "?"), str(e)))
            continue
        for c in found:
            k = key_of(c)
            if k in selected:
                continue
            ok, reason = is_relevant(c.title, src.get("filter", "include_and_exclude"), relevance)
            if ok:
                selected[k] = c
                rejected.pop(k, None)
            elif k not in rejected:
                rejected[k] = (c, reason)

    # The same regulation may be linked both as an original Resmî Gazete page and as the
    # consolidated mevzuat.gov.tr text; keep the consolidated one.
    by_title: dict[str, Candidate] = {}
    for c in list(selected.values()):
        t = fold(c.title)
        other = by_title.get(t)
        if other is None:
            by_title[t] = c
            continue
        drop, keep = (c, other) if other.mevzuat and not c.mevzuat else (other, c)
        if drop.mevzuat and keep.mevzuat:
            continue
        selected.pop(key_of(drop), None)
        rejected[key_of(drop)] = (drop, f"yinelenen belge (tercih edilen: {keep.url})")
        by_title[t] = keep

    for c in selected.values():
        tur = c.mevzuat.tur if c.mevzuat else None
        c.doc_type = c.doc_type or infer_doc_type(c.title, rules, tur)
        c.layer = c.layer or LAYER_BY_TYPE[c.doc_type]
        c.institution = c.institution or default_institution(c.doc_type)
    return DiscoveryResult(list(selected.values()), list(rejected.values()), errors)
