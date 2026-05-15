from typing import Annotated

import json
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from backend.app.ai_review import AIReviewConfig, run_ai_review
from backend.app.config import get_settings
from backend.app.file_parser import SUPPORTED_FILE_TYPES, parse_upload_dataframe, parse_upload_file
from backend.app.qa_engine import available_customers, load_rules_bundle, qa_result_to_csv, run_qa_checks

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Scaffold API for uploading translation files and generating QA reports.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/upload")
async def upload_translation_file(file: Annotated[UploadFile, File(...)]) -> dict[str, object]:
    """Parse .xlsx, .csv, or .tsv uploads and return table metadata plus preview rows."""

    return await parse_upload_file(file)


@app.post("/qa/check")
async def check_translation_qa(
    file: Annotated[UploadFile, File(...)],
    customer_id: Annotated[str, Form()] = "default",
    rules_json: Annotated[str | None, Form()] = None,
) -> dict[str, object]:
    """Parse an uploaded file and run customer-specific QA rules."""

    file_info, dataframe = await parse_upload_dataframe(file)
    rules_override = _rules_override_from_json(rules_json)
    qa_result = run_qa_checks(
        dataframe,
        customer_id=customer_id,
        rules_path=_rules_path(),
        rules_override=rules_override,
    )
    return {"file": file_info, "qa": qa_result}


@app.post("/qa/check/export")
async def export_translation_qa(
    file: Annotated[UploadFile, File(...)],
    customer_id: Annotated[str, Form()] = "default",
    rules_json: Annotated[str | None, Form()] = None,
    export_format: Annotated[str, Form(pattern="^(json|csv)$")] = "json",
) -> Response:
    """Run QA checks and export the report as JSON or CSV."""

    file_info, dataframe = await parse_upload_dataframe(file)
    rules_override = _rules_override_from_json(rules_json)
    qa_result = run_qa_checks(
        dataframe,
        customer_id=customer_id,
        rules_path=_rules_path(),
        rules_override=rules_override,
    )
    report = {"file": file_info, "qa": qa_result}

    if export_format == "csv":
        return Response(
            content=qa_result_to_csv(qa_result),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=qa-report.csv"},
        )

    return JSONResponse(
        content=report,
        headers={"Content-Disposition": "attachment; filename=qa-report.json"},
    )


@app.get("/qa/rules")
def list_qa_rule_customers() -> dict[str, object]:
    """List customer IDs available in the active rules.json file."""

    return {"customers": available_customers(_rules_path())}


@app.get("/qa/rules/{customer_id}")
def get_qa_rules(customer_id: str, include_all: Annotated[bool, Query()] = False) -> dict[str, object]:
    """Return active rules.json content for configuration UI or external inspection."""

    bundle = load_rules_bundle(_rules_path())
    if include_all:
        return bundle
    return {"customer_id": customer_id, "rules": bundle.get("customers", {}).get(customer_id, {})}


@app.post("/ai/review")
async def review_translation_with_ai(
    file: Annotated[UploadFile, File(...)],
    provider: Annotated[str | None, Form()] = None,
) -> dict[str, object]:
    """Run AI-assisted review independently from deterministic QA rules."""

    file_info, dataframe = await parse_upload_dataframe(file)
    review_config = _ai_review_config(provider)
    return {"file": file_info, "ai_review": run_ai_review(dataframe, review_config)}


@app.post("/api/qa/upload")
async def upload_translation_file_legacy(file: Annotated[UploadFile, File(...)]) -> dict[str, object]:
    """Backward-compatible alias for the initial scaffold upload endpoint."""

    return await parse_upload_file(file)


@app.get("/upload/supported-types")
def get_supported_upload_types() -> dict[str, list[str]]:
    """Expose supported upload extensions to the frontend and API users."""

    return {"extensions": sorted(SUPPORTED_FILE_TYPES)}


def _ai_review_config(provider: str | None = None) -> AIReviewConfig:
    selected_provider = provider or settings.ai_review_provider
    if selected_provider not in {"heuristic", "openai", "ollama"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid AI review provider. Supported providers: heuristic, openai, ollama.",
        )
    return AIReviewConfig(
        provider=selected_provider,
        openai_api_key=settings.openai_api_key,
        openai_model=settings.openai_model,
        openai_base_url=settings.openai_base_url,
        ollama_base_url=settings.ollama_base_url,
        ollama_model=settings.ollama_model,
        max_rows=settings.ai_review_max_rows,
    )


def _rules_path() -> Path | None:
    return Path(settings.qa_rules_path) if settings.qa_rules_path else None


def _rules_override_from_json(rules_json: str | None) -> dict[str, object] | None:
    if not rules_json:
        return None
    try:
        payload = json.loads(rules_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid rules_json: {exc.msg}",
        ) from exc
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid rules_json: root value must be a JSON object.",
        )
    return payload


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app.main:app", host=settings.backend_host, port=settings.backend_port, reload=True)
