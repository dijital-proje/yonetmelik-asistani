import json
import math
from collections.abc import Iterator, Sequence
from typing import Any

from mevzuatai.core.interfaces import ChatMessage
from mevzuatai.eval.answerability_eval import VARIANTS, _group, refused
from mevzuatai.eval.stats import (
    brier,
    ece,
    fit_isotonic,
    fit_platt,
    isotonic,
    paired_bootstrap,
    platt,
    wilson,
)
from mevzuatai.generation.answer import NOT_FOUND
from mevzuatai.generation.answerability import SYSTEM, EvidenceJudge, build_judge, evidence_in
from test_generation import FakeLLM, _ra, _svc

RULE = "(1) Madde 7 metni. Azami süre yedi yıldır."


class ScriptedLLM(FakeLLM):
    """Answers the answerability judge with `verdict`, everything else like FakeLLM."""

    def __init__(self, answer: str, verdict: dict[str, Any] | str) -> None:
        super().__init__(answer)
        self.verdict = verdict
        self.judge_calls = 0

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str:
        if messages and messages[0].content == SYSTEM:
            self.judge_calls += 1
            return self.verdict if isinstance(self.verdict, str) else json.dumps(self.verdict)
        return super().complete(
            messages, temperature=temperature, max_tokens=max_tokens, json_mode=json_mode
        )


class BrokenLLM(FakeLLM):
    def complete(self, *a: Any, **k: Any) -> str:
        raise RuntimeError("bağlantı yok")

    def stream(self, *a: Any, **k: Any) -> Iterator[str]:
        yield ""


# ------------------------------------------------------------------ evidence check
def test_evidence_found_exactly_and_after_folding() -> None:
    assert evidence_in("Azami süre yedi yıldır.", RULE)
    assert evidence_in("AZAMİ SURE YEDI YILDIR", RULE)  # case and diacritics do not matter


def test_evidence_with_a_small_copy_slip_is_accepted() -> None:
    src = "Öğrenim ücreti dokuz aya kadar taksitle ödenebilir ve vade farkı uygulanamaz."
    assert evidence_in("Öğrenim ücreti dokuz aya kadar taksitle ödenebilir vade farkı", src)


def test_invented_or_trivial_evidence_is_rejected() -> None:
    assert not evidence_in("Başvuru ücreti 500 liradır.", RULE)
    assert not evidence_in("süre", RULE)  # too short to be evidence
    assert not evidence_in("", RULE)


# ------------------------------------------------------------------ judge
def test_judge_trusts_yes_only_with_evidence_from_a_source() -> None:
    arts = [_ra("7")]
    ok = EvidenceJudge(ScriptedLLM("", {"cevap_var": True, "kaynak": 1, "kanit": "Azami süre yedi yıldır."}))
    v = ok.judge("Azami süre ne?", arts)
    assert v.answerable and v.claimed and v.evidence_found and v.source == 1

    made_up = {"cevap_var": True, "kaynak": 1, "kanit": "Başvuru ücreti 500 liradır."}
    strict = EvidenceJudge(ScriptedLLM("", made_up))
    v = strict.judge("Başvuru ücreti ne kadar?", arts)
    assert v.claimed and not v.evidence_found and not v.answerable
    loose = EvidenceJudge(ScriptedLLM("", made_up), require_evidence=False)
    assert loose.judge("Başvuru ücreti ne kadar?", arts).answerable


def test_judge_wrong_source_number_still_finds_evidence() -> None:
    arts = [_ra("7"), _ra("9")]
    j = EvidenceJudge(ScriptedLLM("", {"cevap_var": True, "kaynak": 7, "kanit": "Madde 9 metni. Azami süre"}))
    v = j.judge("?", arts)
    assert v.source is None and v.evidence_found and v.answerable


def test_judge_no_and_unreadable_answers_refuse() -> None:
    arts = [_ra("7")]
    assert not EvidenceJudge(ScriptedLLM("", {"cevap_var": False})).judge("?", arts).answerable
    assert not EvidenceJudge(ScriptedLLM("", "bilmiyorum")).judge("?", arts).answerable
    assert not EvidenceJudge(ScriptedLLM("", {"cevap_var": True})).judge("?", arts).answerable
    assert not EvidenceJudge(ScriptedLLM("", {})).judge("?", []).answerable


def test_judge_fails_open_when_the_model_is_down() -> None:
    v = EvidenceJudge(BrokenLLM("")).judge("?", [_ra("7")])
    assert v.answerable and v.raw.startswith("hata")


def test_build_judge_modes() -> None:
    llm = FakeLLM("")
    assert build_judge(llm, "none") is None
    assert build_judge(llm, "llm").name == "llm"  # type: ignore[union-attr]
    assert build_judge(llm, "llm_evidence").name == "llm+kanıt"  # type: ignore[union-attr]


# ------------------------------------------------------------------ in the answer service
ANSWER = "Azami süre yedi yıldır [K1]."


def test_service_refuses_when_judge_says_sources_do_not_answer() -> None:
    llm = ScriptedLLM(ANSWER, {"cevap_var": False})
    a = _svc(llm, answerability="llm_evidence").answer("Başvuru ücreti ne kadar?")
    assert a.not_found and a.answer == NOT_FOUND
    assert "soruyu yanıtlamıyor" in a.warnings[0]
    assert a.retrieval_debug["answerability"]["answerable"] is False
    assert llm.judge_calls == 1


def test_service_answers_when_judge_finds_evidence() -> None:
    llm = ScriptedLLM(ANSWER, {"cevap_var": True, "kaynak": 1, "kanit": "Azami süre yedi yıldır."})
    a = _svc(llm, answerability="llm_evidence").answer("Azami süre ne?")
    assert not a.not_found and "yedi yıl" in a.answer


def test_service_without_judge_never_asks_it() -> None:
    llm = ScriptedLLM(ANSWER, {"cevap_var": False})
    a = _svc(llm).answer("Azami süre ne?")
    assert not a.not_found and llm.judge_calls == 0


def test_stream_skips_the_draft_when_unanswerable() -> None:
    llm = ScriptedLLM(ANSWER, {"cevap_var": False})
    events = list(_svc(llm, answerability="llm_evidence").stream("Başvuru ücreti ne kadar?"))
    assert not [e for e in events if e["type"] == "token"]
    assert events[-1]["answer"]["not_found"]
    assert llm.judge_calls == 1  # verdict computed once, reused by answer()


# ------------------------------------------------------------------ AR-6 decisions
def test_variant_refusal_rules() -> None:
    low = {"puan": 0.1, "bulunamadi": None, "iddia": None, "kanit_bulundu": None}
    passed = {"puan": 0.9, "bulunamadi": False, "iddia": True, "kanit_bulundu": False}
    assert all(refused(low, v, 0.4) for v in VARIANTS)
    assert [refused(passed, v, 0.4) for v in VARIANTS] == [False, False, True]
    said_no = passed | {"iddia": False}
    assert [refused(said_no, v, 0.4) for v in VARIANTS] == [False, True, True]
    model_nf = passed | {"bulunamadi": True}
    assert all(refused(model_nf, v, 0.4) for v in VARIANTS)


def test_groups() -> None:
    assert _group({"id": "cb-h-01", "kaynak_maddeler": [], "zorluk": "zor"}) == "cevapsız · zor"
    assert _group({"id": "smoke-na-1", "kaynak_maddeler": []}) == "cevapsız · eski"
    assert _group({"id": "cb-k-11", "kaynak_maddeler": ["x"]}) == "cevaplanabilir · kontrol"
    assert _group({"id": "q-0001", "kaynak_maddeler": ["x"]}) == "cevaplanabilir · ana set"


# ------------------------------------------------------------------ statistics
def test_wilson_interval() -> None:
    lo, hi = wilson(0, 10)
    assert lo == 0.0 and 0.25 < hi < 0.35
    lo, hi = wilson(5, 10)
    assert lo < 0.5 < hi
    assert all(math.isnan(x) for x in wilson(0, 0))


def test_paired_bootstrap_difference() -> None:
    a = [0.0] * 20
    b = [1.0] * 10 + [0.0] * 10
    d, lo, hi = paired_bootstrap(a, b)
    assert d == 0.5 and 0.25 < lo < d < hi < 0.75
    d, lo, hi = paired_bootstrap(a, a)
    assert d == lo == hi == 0.0


def test_calibration_measures() -> None:
    conf = [0.9, 0.9, 0.1, 0.1]
    assert ece(conf, [True, True, False, False]) < 0.11
    assert ece(conf, [False, False, True, True]) > 0.8
    assert brier([1.0, 0.0], [True, False]) == 0.0


def test_platt_and_isotonic_learn_a_monotone_map() -> None:
    x = [0.1, 0.2, 0.3, 0.7, 0.8, 0.9]
    y = [False, False, True, False, True, True]
    a, b = fit_platt(x, y)
    assert a > 0 and platt(a, b, 0.9) > platt(a, b, 0.1)
    steps = fit_isotonic(x, y)
    vals = [isotonic(steps, v) for v in x]
    assert vals == sorted(vals) and vals[0] == 0.0 and vals[-1] == 1.0


# ------------------------------------------------------------------ AR-7 inputs
def test_calibration_points_from_saved_runs(tmp_path: Any) -> None:
    from mevzuatai.eval.calibration_eval import _correct, test_points

    assert _correct(["a:md1"], ["b:md2", "a:md1"]) and not _correct([], ["a:md1"])
    rows = [
        {"puan": 0.9, "bulunamadi": False, "guven": 0.8, "altin": ["a:md1"], "atiflar": ["a:md1"]},
        {"puan": 0.9, "bulunamadi": False, "guven": 0.7, "altin": [], "atiflar": ["a:md1"]},
        {"puan": 0.9, "bulunamadi": True, "guven": 0.0, "altin": [], "atiflar": []},
        {"puan": 0.1, "bulunamadi": None, "guven": None, "altin": [], "atiflar": []},
    ]
    p = tmp_path / "raw.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows), "utf-8")
    assert test_points(p, 0.4) == [(0.8, True), (0.7, False)]
