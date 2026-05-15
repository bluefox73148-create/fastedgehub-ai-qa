from pathlib import Path

import pandas as pd

from backend.app.qa_engine import run_qa_checks

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
RULES = ROOT / "docs" / "demo-rules.json"


def load_sample(name: str) -> pd.DataFrame:
    return pd.read_csv(SAMPLES / name, sep="\t")


def issue_types(result: dict) -> set[str]:
    return {issue["rule_type"] for issue in result["issues"]}


def test_normal_translation_has_no_qa_issues() -> None:
    result = run_qa_checks(load_sample("normal_translation.tsv"), customer_id="demo", rules_path=RULES)

    assert result["risk_level"] == "low"
    assert result["summary"]["total_issues"] == 0


def test_wild_translation_is_high_risk_terminology_issue() -> None:
    result = run_qa_checks(load_sample("wild_translated.tsv"), customer_id="demo", rules_path=RULES)

    assert result["risk_level"] == "high"
    assert any(issue["rule_type"] == "terminology" and issue["risk_level"] == "high" for issue in result["issues"])


def test_missing_variable_is_detected() -> None:
    result = run_qa_checks(load_sample("variable_missing.tsv"), customer_id="demo", rules_path=RULES)

    assert "variable" in issue_types(result)
    assert any("{{amount}}" in issue["expected"] for issue in result["issues"])


def test_ui_length_over_150_percent_is_detected() -> None:
    result = run_qa_checks(load_sample("ui_too_long.tsv"), customer_id="demo", rules_path=RULES)

    assert "ui_length" in issue_types(result)
    assert result["summary"]["by_rule"]["ui_length"] == 1


def test_machine_translation_traces_are_detected() -> None:
    result = run_qa_checks(load_sample("mt_trace.tsv"), customer_id="demo", rules_path=RULES)

    assert "mt_trace" in issue_types(result)
    assert result["summary"]["by_rule"]["mt_trace"] >= 2
