from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"

client = TestClient(app)


def upload_file(path: Path, endpoint: str = "/qa/check", data: dict[str, str] | None = None):
    with path.open("rb") as file_handle:
        return client.post(
            endpoint,
            data=data or {"customer_id": "default"},
            files={"file": (path.name, file_handle, "text/tab-separated-values")},
        )


def test_health_check() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_upload_preview_endpoint() -> None:
    response = upload_file(SAMPLES / "normal_translation.tsv", endpoint="/upload", data={})

    assert response.status_code == 200
    payload = response.json()
    assert payload["filename"] == "normal_translation.tsv"
    assert payload["file_type"] == "tsv"
    assert payload["total_rows"] == 3
    assert payload["columns"] == ["source", "target", "context"]


def test_qa_check_endpoint_detects_wild_translation() -> None:
    response = upload_file(SAMPLES / "wild_translated.tsv")

    assert response.status_code == 200
    payload = response.json()
    assert payload["qa"]["risk_level"] == "high"
    assert any(issue["rule_type"] == "terminology" for issue in payload["qa"]["issues"])


def test_rules_endpoint_lists_customers() -> None:
    response = client.get("/qa/rules")

    assert response.status_code == 200
    assert "default" in response.json()["customers"]


def test_csv_export_endpoint_returns_report() -> None:
    response = upload_file(
        SAMPLES / "qa_mixed_cases.tsv",
        endpoint="/qa/check/export",
        data={"customer_id": "default", "export_format": "csv"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "rule_type" in response.text
    assert "terminology" in response.text


def test_ai_review_endpoint_returns_independent_suggestions() -> None:
    response = upload_file(
        SAMPLES / "mt_trace.tsv",
        endpoint="/ai/review",
        data={"provider": "heuristic"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ai_review"]["provider"] == "heuristic"
    assert payload["ai_review"]["summary"]["suggestions_count"] >= 2
    assert "suggestions" in payload["ai_review"]
