from pathlib import Path

import pandas as pd

from backend.app.ai_review import AIReviewConfig, run_ai_review

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"


def load_sample(name: str) -> pd.DataFrame:
    return pd.read_csv(SAMPLES / name, sep="\t")


def test_heuristic_ai_review_returns_independent_suggestions() -> None:
    result = run_ai_review(load_sample("mt_trace.tsv"), AIReviewConfig(provider="heuristic"))

    assert result["provider"] == "heuristic"
    assert result["summary"]["suggestions_count"] >= 2
    assert {item["category"] for item in result["suggestions"]} >= {"machine_translation_trace", "naturalness"}
    assert all("confidence" in item and "severity" in item and "suggestion" in item for item in result["suggestions"])


def test_openai_without_api_key_returns_configuration_suggestion() -> None:
    result = run_ai_review(load_sample("normal_translation.tsv"), AIReviewConfig(provider="openai", openai_api_key=None))

    assert result["provider"] == "openai"
    assert result["suggestions"][0]["category"] == "configuration"
