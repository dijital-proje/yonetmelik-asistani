"""M13: the legislation as it stood on a date, and transitional articles whose time has passed.

Official sources publish only the consolidated current text. What they keep are the inline
amendment notes ("(Değişik:RG-28/2/2026-33182)", "(Ek fıkra:...)", "(Mülga:...)"), parsed per
article and per paragraph (M2). From these this module derives, for a reference date such as
a student's entry year:

- the state of every paragraph then: unchanged, added later, changed later, repealed later;
- the article text then, *only where it can be rebuilt exactly*: when everything that changed
  afterwards is a whole added paragraph, dropping it gives the old text. A changed or repealed
  paragraph's earlier wording is not published, so it is reported as unknown, never guessed.

Transitional articles (geçici maddeler) of the Yükseköğretim Kanunu are mostly one-off
windows: "bu maddenin yürürlüğe girdiği tarihten itibaren dört ay içinde başvurmaları
şartıyla ... 2026-2027 eğitim-öğretim yılında öğrenimlerine başlayabilirler". Their dates are
extracted so that an expired window is not presented as a current right (D-035).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from mevzuatai.core.models import AmendmentNote, Article

# ------------------------------------------------------------------ paragraph timeline
UNCHANGED = "değişmedi"
ADDED = "sonradan_eklendi"
CHANGED = "sonradan_değişti"
PARTLY = "sonradan_kısmen_değişti"  # a phrase/sentence was added, changed or repealed
REPEALED = "sonradan_kaldırıldı"

_WHOLE = re.compile(r"^\(\s*(ek|ek\s+fıkra|ek\s+madde)\s*:", re.I)
_WHOLE_CHANGE = re.compile(
    r"^\(\s*(değişik|değişik\s+fıkra|başlığı\s+ile\s+birlikte\s+değişik)\s*:", re.I
)
_WHOLE_REPEAL = re.compile(r"^\(\s*(mülga|mülga\s+fıkra)\s*:", re.I)


def _after(n: AmendmentNote, ref: date) -> bool:
    return n.note_date is not None and n.note_date > ref


def _leading(text: str) -> str:
    """The text after the paragraph number, where a note on the whole paragraph stands."""
    return re.sub(r"^\s*\(\d+\)\s*", "", text).lstrip()


def _whole(n: AmendmentNote, text: str) -> bool:
    return _leading(text).startswith(n.raw.strip())


def _state(notes: list[AmendmentNote], text: str, ref: date) -> tuple[str, list[AmendmentNote]]:
    later = [n for n in notes if _after(n, ref)]
    if not later:
        return UNCHANGED, []
    whole = [n for n in later if _whole(n, text)]
    raws = [n.raw.strip() for n in whole]
    if any(_WHOLE.match(r) for r in raws):
        return ADDED, later
    if any(_WHOLE_REPEAL.match(r) for r in raws):
        return REPEALED, later
    if any(_WHOLE_CHANGE.match(r) for r in raws):
        return CHANGED, later
    return PARTLY, later


@dataclass
class ParagraphState:
    number: int | None  # None: the article as a whole
    status: str
    changes: list[AmendmentNote] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "fikra": self.number,
            "durum": self.status,
            "degisiklikler": [
                {
                    "tur": n.kind,
                    "tarih": n.note_date.isoformat() if n.note_date else None,
                    "kaynak": n.reference,
                    "not": n.raw,
                }
                for n in self.changes
            ],
        }


@dataclass
class PointInTime:
    ref: date
    article: ParagraphState
    paragraphs: list[ParagraphState]
    text: str | None  # the text on `ref` when it can be rebuilt exactly, else None

    @property
    def changed(self) -> bool:
        return self.article.status != UNCHANGED or any(
            p.status != UNCHANGED for p in self.paragraphs
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "referans_tarihi": self.ref.isoformat(),
            "madde": self.article.to_dict(),
            "fikralar": [p.to_dict() for p in self.paragraphs if p.status != UNCHANGED],
            "o_tarihteki_metin": self.text,
            "yeniden_kurulabilir": self.text is not None,
        }

    def summary(self) -> str | None:
        """One line for the answer's warnings, in Turkish."""
        if not self.changed:
            return None
        when = f"{self.ref.day}/{self.ref.month}/{self.ref.year}"
        if self.article.status == ADDED:
            d = self.article.changes[0].note_date
            return (
                f"Bu madde {when} tarihinde yoktu; {d:%d/%m/%Y} tarihinde eklendi." if d else None
            )
        parts = []
        for p in self.paragraphs:
            if p.status == UNCHANGED:
                continue
            d = max(n.note_date for n in p.changes if n.note_date)
            label = {ADDED: "eklendi", CHANGED: "değiştirildi", REPEALED: "kaldırıldı",
                     PARTLY: "kısmen değiştirildi"}[p.status]  # fmt: skip
            parts.append(f"f. {p.number} {d:%d/%m/%Y} tarihinde {label}")
        if self.article.status in (CHANGED, PARTLY, REPEALED) and not parts:
            d = max(n.note_date for n in self.article.changes if n.note_date)
            parts.append(f"madde {d:%d/%m/%Y} tarihinde değiştirildi")
        tail = (
            " O tarihteki metin, sonradan eklenen fıkralar çıkarılarak gösterilebilir."
            if self.text is not None
            else " Değişen hükmün eski metni resmî kaynaklarda yayımlanmadığı için gösterilemez."
        )
        return f"{when} sonrasında: " + "; ".join(parts) + "." + tail


def point_in_time(article: Article, ref: date) -> PointInTime:
    art_status, art_changes = _state(article.amendments, article.text, ref)
    paras = []
    for p in article.paragraphs:
        status, changes = _state(p.amendments, p.text, ref)
        paras.append(ParagraphState(p.number, status, changes))
    text: str | None
    if art_status == ADDED:
        text = None  # nothing to show: the article did not exist
    elif art_status != UNCHANGED or any(p.status not in (UNCHANGED, ADDED) for p in paras):
        text = None  # an earlier wording is needed and is not published
    elif any(p.status == ADDED for p in paras):
        kept = [p.text for p, s in zip(article.paragraphs, paras, strict=True) if s.status != ADDED]
        text = "\n".join(kept) if kept else None
    else:
        text = article.text
    return PointInTime(ref, ParagraphState(None, art_status, art_changes), paras, text)


# ------------------------------------------------------------------ transitional articles
_NUM = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8,
        "dokuz": 9, "on": 10, "onbeş": 15, "on beş": 15, "otuz": 30, "kırkbeş": 45}  # fmt: skip
_WINDOW = re.compile(
    r"(?:yürürlüğe\s+girdiği|yayımı|yayımlandığı)\s+tarih(?:in)?[td]en\s+itibaren\s+"
    r"(\d+|on\s+beş|[a-zçğıöşü]+)\s+(ay|gün|yıl)(?:lık)?\s+(?:başvuru\s+süresi|içinde)",
    re.I,
)
_UNTIL = re.compile(r"(\d{1,2})[./](\d{1,2})[./](\d{4})\s+tarihine\s+kadar", re.I)
# "... yılında öğrenimlerine başlayabilirler": the year the right is for ("yılından başlamak üzere" is a range start).
_YEAR = re.compile(r"(\d{4})\s*[-–]\s*(\d{4})\s+eğitim[\s-]*öğretim\s+yılında(?!n)", re.I)


def is_transitional(article: Article) -> bool:
    return bool(re.match(r"(X\w+-)?G", article.number))


def _add(d: date, n: int, unit: str) -> date:
    if unit == "gün":
        return date.fromordinal(d.toordinal() + n)
    months = n * (12 if unit == "yıl" else 1)
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError(d)


@dataclass
class TransitionalDates:
    enacted: date | None
    deadlines: list[date]  # application windows and "tarihine kadar" limits
    years: list[tuple[int, int]]  # academic years named ("2026-2027 eğitim-öğretim yılında")

    def status(self, today: date) -> str | None:
        """'suresi_doldu': every date found has passed; 'basvuru_suresi_doldu': the application
        window closed but the named academic year is still running; None: nothing found or still open."""
        if not self.deadlines and not self.years:
            return None
        window_closed = bool(self.deadlines) and max(self.deadlines) < today
        years_over = bool(self.years) and date(max(y for _, y in self.years), 8, 31) < today
        if (window_closed or not self.deadlines) and (years_over or not self.years):
            return "suresi_doldu"
        if window_closed:
            return "basvuru_suresi_doldu"
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "yururluk": self.enacted.isoformat() if self.enacted else None,
            "son_tarihler": [d.isoformat() for d in self.deadlines],
            "egitim_yillari": [f"{a}-{b}" for a, b in self.years],
        }


def transitional_dates(article: Article) -> TransitionalDates | None:
    if not is_transitional(article):
        return None
    enacted = (
        next((n.note_date for n in article.amendments if n.kind == "ek" and n.note_date), None)
        or article.valid_from
    )
    text = " ".join(article.text.split())
    deadlines = []
    for m in _WINDOW.finditer(text):
        raw = m.group(1).lower()
        n = int(raw) if raw.isdigit() else _NUM.get(raw.replace("  ", " "))
        if n and enacted:
            deadlines.append(_add(enacted, n, m.group(2).lower()))
    for m in _UNTIL.finditer(text):
        try:
            deadlines.append(date(int(m.group(3)), int(m.group(2)), int(m.group(1))))
        except ValueError:
            continue
    years = [(int(a), int(b)) for a, b in _YEAR.findall(text) if int(b) == int(a) + 1]
    return TransitionalDates(enacted, sorted(set(deadlines)), sorted(set(years)))


def expiry_warning(article: Article, today: date) -> str | None:
    """A Turkish warning for a transitional article whose time has passed, else None."""
    td = transitional_dates(article)
    if td is None:
        return None
    st = td.status(today)
    if st == "suresi_doldu":
        last = max([*td.deadlines, *(date(b, 8, 31) for _, b in td.years)])
        return (
            f"Bu geçici madde süreli bir düzenlemedir ve süresi dolmuştur (en geç {last:%d/%m/%Y}); "
            "bugün yeni bir başvuru hakkı vermez."
        )
    if st == "basvuru_suresi_doldu":
        return (
            f"Bu geçici maddedeki başvuru süresi {max(td.deadlines):%d/%m/%Y} tarihinde dolmuştur."
        )
    return None
