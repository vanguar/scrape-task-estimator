from __future__ import annotations

import pytest


def _make_result(output_records: int = 0, warnings: list[str] | None = None) -> dict:
    return {
        "quality_report": {"output_records": output_records},
        "warnings": warnings or [],
        "errors": [],
        "diagnostics_notes": [],
        "recovery_artifacts": [],
        "runner_status": "ok",
        "cleaner_status": "ok",
    }


HARD_WARNING = "[KNOWN HARD DOMAIN] amazon.com — known WAF/anti-bot protection. API recommended."
OTHER_WARNING = "Some other warning"


# --- _looks_like_hard_domain_block ---

def test_hard_domain_block_detected():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(warnings=[HARD_WARNING])
    assert cop._looks_like_hard_domain_block(result) is True


def test_hard_domain_block_not_detected_without_prefix():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(warnings=[OTHER_WARNING])
    assert cop._looks_like_hard_domain_block(result) is False


def test_hard_domain_block_empty_warnings():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    assert cop._looks_like_hard_domain_block(_make_result()) is False


def test_hard_domain_block_none_warnings():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    assert cop._looks_like_hard_domain_block({"warnings": None}) is False


# --- _extract_hard_domain_notes ---

def test_extract_hard_domain_notes_returns_matching():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(warnings=[HARD_WARNING, OTHER_WARNING])
    notes = cop._extract_hard_domain_notes(result)
    assert notes == [HARD_WARNING]
    assert OTHER_WARNING not in notes


def test_extract_hard_domain_notes_empty_when_none():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    assert cop._extract_hard_domain_notes(_make_result()) == []


def test_extract_hard_domain_notes_multiple():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    w1 = "[KNOWN HARD DOMAIN] amazon.com — note1"
    w2 = "[KNOWN HARD DOMAIN] linkedin.com — note2"
    notes = cop._extract_hard_domain_notes(_make_result(warnings=[w1, w2, OTHER_WARNING]))
    assert notes == [w1, w2]


# --- _extract_top_findings: hard domain finding ---

def test_hard_domain_finding_added_on_zero_records():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(output_records=0, warnings=[HARD_WARNING])
    findings = cop._extract_top_findings({}, result, "en")
    titles = [f.title for f in findings]
    assert any("domain" in t.lower() or "block" in t.lower() for t in titles)


def test_hard_domain_finding_severity_is_error():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(output_records=0, warnings=[HARD_WARNING])
    findings = cop._extract_top_findings({}, result, "en")
    hard_findings = [f for f in findings if f.title and ("domain" in f.title.lower() or "block" in f.title.lower())]
    assert hard_findings
    assert hard_findings[0].severity == "error"


def test_hard_domain_finding_evidence_contains_warning():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(output_records=0, warnings=[HARD_WARNING])
    findings = cop._extract_top_findings({}, result, "en")
    all_evidence = [e for f in findings for e in (f.evidence or [])]
    assert HARD_WARNING in all_evidence


def test_hard_domain_finding_not_added_when_records_present():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(output_records=5, warnings=[HARD_WARNING])
    findings = cop._extract_top_findings({}, result, "en")
    from app.operator_copilot import TRANSLATIONS
    hard_title = TRANSLATIONS["en"]["finding_hard_domain_title"]
    assert not any(f.title == hard_title for f in findings)


def test_hard_domain_finding_not_added_without_warning():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(output_records=0, warnings=[OTHER_WARNING])
    findings = cop._extract_top_findings({}, result, "en")
    from app.operator_copilot import TRANSLATIONS
    hard_title = TRANSLATIONS["en"]["finding_hard_domain_title"]
    assert not any(f.title == hard_title for f in findings)


# --- multilingual translations ---

@pytest.mark.parametrize("lang,expected_fragment", [
    ("en", "block"),
    ("ru", "блок"),
    ("de", "blockiert"),
    ("uk", "блокує"),
])
def test_hard_domain_title_translated(lang: str, expected_fragment: str):
    from app.operator_copilot import TRANSLATIONS
    title = TRANSLATIONS[lang]["finding_hard_domain_title"]
    assert expected_fragment.lower() in title.lower()


@pytest.mark.parametrize("lang", ["en", "ru", "de", "uk"])
def test_hard_domain_explanation_present(lang: str):
    from app.operator_copilot import TRANSLATIONS
    explanation = TRANSLATIONS[lang]["finding_hard_domain_explanation"]
    assert explanation and len(explanation) > 10


# --- _lang accepts "ru" ---

def test_lang_accepts_ru():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    assert cop._lang("ru") == "ru"


def test_lang_ru_finding_title():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(output_records=0, warnings=[HARD_WARNING])
    findings = cop._extract_top_findings({}, result, "ru")
    from app.operator_copilot import TRANSLATIONS
    hard_title = TRANSLATIONS["ru"]["finding_hard_domain_title"]
    assert any(f.title == hard_title for f in findings)


def test_lang_de_finding_title():
    from app.operator_copilot import OperatorCopilot
    cop = OperatorCopilot()
    result = _make_result(output_records=0, warnings=[HARD_WARNING])
    findings = cop._extract_top_findings({}, result, "de")
    from app.operator_copilot import TRANSLATIONS
    hard_title = TRANSLATIONS["de"]["finding_hard_domain_title"]
    assert any(f.title == hard_title for f in findings)
