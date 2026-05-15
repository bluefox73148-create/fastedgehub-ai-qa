from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Literal

import pandas as pd

from backend.app.qa_engine import CONTEXT_COLUMN_CANDIDATES, SOURCE_COLUMN_CANDIDATES, TARGET_COLUMN_CANDIDATES

AIReviewProvider = Literal["heuristic", "openai", "ollama"]
AISeverity = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class AIReviewConfig:
    """Connection settings for optional external AI review providers."""

    provider: AIReviewProvider = "heuristic"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    max_rows: int = 20


def run_ai_review(dataframe: pd.DataFrame, config: AIReviewConfig) -> dict[str, Any]:
    """Run AI-assisted review independently from the deterministic QA rule engine."""

    source_column = _detect_column(dataframe, SOURCE_COLUMN_CANDIDATES) or _fallback_column(dataframe, 0)
    target_column = _detect_column(dataframe, TARGET_COLUMN_CANDIDATES) or _fallback_column(dataframe, 1)
    context_column = _detect_column(dataframe, CONTEXT_COLUMN_CANDIDATES)

    if source_column is None or target_column is None:
        return {
            "provider": config.provider,
            "model": _model_name(config),
            "summary": {"severity": "high", "confidence": 0.9, "suggestions_count": 1},
            "suggestions": [
                _suggestion(
                    row_number=0,
                    category="context_consistency",
                    severity="high",
                    confidence=0.9,
                    message="Cannot detect source and target columns for AI review.",
                    suggestion="Use columns named source/target or place source and target in the first two columns.",
                )
            ],
        }

    rows = _rows_for_review(dataframe, source_column, target_column, context_column, config.max_rows)
    if config.provider == "openai":
        suggestions = _review_with_openai(rows, config)
    elif config.provider == "ollama":
        suggestions = _review_with_ollama(rows, config)
    else:
        suggestions = _review_with_heuristics(rows)

    return {
        "provider": config.provider,
        "model": _model_name(config),
        "columns": {"source": source_column, "target": target_column, "context": context_column},
        "summary": _summary(suggestions),
        "suggestions": suggestions,
    }


def _review_with_openai(rows: list[dict[str, Any]], config: AIReviewConfig) -> list[dict[str, Any]]:
    if not config.openai_api_key:
        return [
            _suggestion(
                row_number=0,
                category="configuration",
                severity="medium",
                confidence=1.0,
                message="OpenAI provider selected but OPENAI_API_KEY is not configured.",
                suggestion="Set OPENAI_API_KEY or use provider=heuristic/ollama.",
            )
        ]

    payload = {
        "model": config.openai_model,
        "messages": _messages(rows),
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    response = _post_json(
        f"{config.openai_base_url.rstrip('/')}/chat/completions",
        payload,
        headers={"Authorization": f"Bearer {config.openai_api_key}"},
    )
    content = response.get("choices", [{}])[0].get("message", {}).get("content", "{}")
    return _suggestions_from_model_content(content)


def _review_with_ollama(rows: list[dict[str, Any]], config: AIReviewConfig) -> list[dict[str, Any]]:
    payload = {
        "model": config.ollama_model,
        "messages": _messages(rows),
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.2},
    }
    try:
        response = _post_json(f"{config.ollama_base_url.rstrip('/')}/api/chat", payload)
    except RuntimeError as exc:
        return [
            _suggestion(
                row_number=0,
                category="configuration",
                severity="medium",
                confidence=0.8,
                message=f"Ollama review request failed: {exc}",
                suggestion="Start Ollama locally or switch to provider=heuristic/openai.",
            )
        ]
    content = response.get("message", {}).get("content", "{}")
    return _suggestions_from_model_content(content)


def _review_with_heuristics(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Local deterministic fallback that mirrors the AI review output contract."""

    suggestions: list[dict[str, Any]] = []
    for row in rows:
        source = row["source"]
        target = row["target"]
        row_number = int(row["row_number"])

        if _literal_overlap(source, target) >= 0.65 and len(_english_tokens(source)) >= 3:
            suggestions.append(
                _suggestion(
                    row_number=row_number,
                    category="machine_translation_trace",
                    severity="medium",
                    confidence=0.78,
                    message="Target keeps too many source English tokens and may be over-literal machine translation.",
                    suggestion="Rewrite naturally in the target language while preserving protected product terms.",
                )
            )
        residue = _english_residue(target)
        if residue:
            suggestions.append(
                _suggestion(
                    row_number=row_number,
                    category="machine_translation_trace",
                    severity="medium",
                    confidence=0.74,
                    message=f"Possible unintended English residue: {' / '.join(residue)}.",
                    suggestion="Localize residual English unless it is an approved protected term.",
                )
            )
        if _abnormal_punctuation(target):
            suggestions.append(
                _suggestion(
                    row_number=row_number,
                    category="naturalness",
                    severity="low",
                    confidence=0.72,
                    message="Repeated punctuation may make the translation look machine-generated or unpolished.",
                    suggestion="Normalize punctuation according to the target locale style guide.",
                )
            )
        if len(target) > max(len(source), 1) * 1.8:
            suggestions.append(
                _suggestion(
                    row_number=row_number,
                    category="naturalness",
                    severity="medium",
                    confidence=0.68,
                    message="Target is much longer than source and may sound verbose or unnatural in UI.",
                    suggestion="Shorten the translation while preserving meaning and UI constraints.",
                )
            )
        if source and target and not _shares_numbers(source, target):
            suggestions.append(
                _suggestion(
                    row_number=row_number,
                    category="semantic_shift",
                    severity="medium",
                    confidence=0.66,
                    message="Numeric content differs between source and target, which may indicate semantic drift.",
                    suggestion="Verify numbers, amounts, and placeholders against the source.",
                )
            )

    return suggestions


def _messages(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    system = (
        "You are an AI translation QA reviewer. Analyze naturalness, machine translation traces, "
        "semantic deviation, and context consistency. Return JSON only with a top-level 'suggestions' array. "
        "Each item must include row_number, category, severity (low|medium|high), confidence (0-1), message, suggestion."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps({"rows": rows}, ensure_ascii=False)},
    ]


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - URL is configured by deployer.
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(str(exc)) from exc


def _suggestions_from_model_content(content: str) -> list[dict[str, Any]]:
    try:
        payload = json.loads(content)
    except json.JSONDecodeError:
        return [
            _suggestion(
                row_number=0,
                category="model_output",
                severity="medium",
                confidence=0.5,
                message="AI provider returned non-JSON output.",
                suggestion=content[:500],
            )
        ]

    suggestions = payload.get("suggestions", []) if isinstance(payload, dict) else []
    return [_normalize_suggestion(item) for item in suggestions if isinstance(item, dict)]


def _rows_for_review(
    dataframe: pd.DataFrame,
    source_column: str,
    target_column: str,
    context_column: str | None,
    max_rows: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row_index, row in dataframe.head(max_rows).iterrows():
        rows.append(
            {
                "row_number": int(row_index) + 2,
                "source": _cell_to_text(row.get(source_column)),
                "target": _cell_to_text(row.get(target_column)),
                "context": _cell_to_text(row.get(context_column)) if context_column else "",
            }
        )
    return rows


def _suggestion(
    *,
    row_number: int,
    category: str,
    severity: AISeverity,
    confidence: float,
    message: str,
    suggestion: str,
) -> dict[str, Any]:
    return {
        "row_number": row_number,
        "category": category,
        "severity": severity,
        "confidence": round(max(0.0, min(confidence, 1.0)), 2),
        "message": message,
        "suggestion": suggestion,
    }


def _normalize_suggestion(item: dict[str, Any]) -> dict[str, Any]:
    severity = item.get("severity") if item.get("severity") in {"low", "medium", "high"} else "medium"
    return _suggestion(
        row_number=int(item.get("row_number", 0) or 0),
        category=str(item.get("category", "ai_review")),
        severity=severity,
        confidence=float(item.get("confidence", 0.5) or 0.5),
        message=str(item.get("message", "AI review suggestion")),
        suggestion=str(item.get("suggestion", "Review this translation.")),
    )


def _summary(suggestions: list[dict[str, Any]]) -> dict[str, Any]:
    severity_order = {"low": 1, "medium": 2, "high": 3}
    highest = "low"
    confidence = 0.0
    for item in suggestions:
        severity = item.get("severity", "medium")
        if severity_order[severity] > severity_order[highest]:
            highest = severity
        confidence += float(item.get("confidence", 0))
    return {
        "severity": highest,
        "confidence": round(confidence / len(suggestions), 2) if suggestions else 1.0,
        "suggestions_count": len(suggestions),
    }


def _model_name(config: AIReviewConfig) -> str:
    if config.provider == "openai":
        return config.openai_model
    if config.provider == "ollama":
        return config.ollama_model
    return "local-heuristic"


def _detect_column(dataframe: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    normalized_columns = {str(column).strip().lower(): str(column) for column in dataframe.columns}
    for candidate in candidates:
        if candidate.lower() in normalized_columns:
            return normalized_columns[candidate.lower()]
    return None


def _fallback_column(dataframe: pd.DataFrame, index: int) -> str | None:
    if len(dataframe.columns) <= index:
        return None
    return str(dataframe.columns[index])


def _cell_to_text(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value)


def _english_tokens(text: str) -> list[str]:
    return [token.lower() for token in re.findall(r"[A-Za-z]+", text)]


def _literal_overlap(source: str, target: str) -> float:
    source_tokens = set(_english_tokens(source))
    if not source_tokens:
        return 0.0
    target_tokens = set(_english_tokens(target))
    return len(source_tokens & target_tokens) / len(source_tokens)


def _english_residue(text: str) -> list[str]:
    return re.findall(r"[A-Za-z]{3,}", text)


def _abnormal_punctuation(text: str) -> str:
    match = re.search(r"([!！?？.。])\1{2,}", text)
    return match.group(0) if match else ""


def _shares_numbers(source: str, target: str) -> bool:
    source_numbers = re.findall(r"\d+", source)
    target_numbers = re.findall(r"\d+", target)
    return source_numbers == target_numbers
