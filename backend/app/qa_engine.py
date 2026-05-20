from __future__ import annotations

import copy
import json
import re
import string
from collections import Counter, defaultdict
from io import StringIO
from pathlib import Path
from typing import Any, Literal

import pandas as pd

RiskLevel = Literal["low", "medium", "high"]
RuleType = Literal["terminology", "variable", "consistency", "ui_length", "duplicate", "mt_trace"]

DEFAULT_VARIABLE_PATTERNS = ("%s", "%d", "{{amount}}", "{0}", "<GO>")
RISK_ORDER: dict[RiskLevel, int] = {"low": 1, "medium": 2, "high": 3}
SOURCE_COLUMN_CANDIDATES = ("source", "src", "原文", "源文", "key")
TARGET_COLUMN_CANDIDATES = ("target", "translation", "译文", "目标", "zh", "cn")
CONTEXT_COLUMN_CANDIDATES = ("context", "scene", "scenario", "场景", "上下文")
RULE_TYPES: tuple[RuleType, ...] = ("terminology", "variable", "consistency", "ui_length", "duplicate", "mt_trace")


def run_qa_checks(
    dataframe: pd.DataFrame,
    *,
    customer_id: str = "default",
    rules_path: Path | None = None,
    rules_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run translation QA checks and return structured JSON results."""

    rules_bundle = load_rules_bundle(rules_path, rules_override)
    rules = resolve_customer_rules(rules_bundle, customer_id)
    source_column = _detect_column(dataframe, SOURCE_COLUMN_CANDIDATES) or _fallback_column(dataframe, 0)
    target_column = _detect_column(dataframe, TARGET_COLUMN_CANDIDATES) or _fallback_column(dataframe, 1)
    context_column = _detect_column(dataframe, CONTEXT_COLUMN_CANDIDATES)

    if source_column is None or target_column is None:
        return _empty_result("high", "Cannot detect source and target columns for QA checks.", customer_id, rules)

    issues: list[dict[str, Any]] = []
    for row_index, row in dataframe.iterrows():
        source = _cell_to_text(row.get(source_column))
        target = _cell_to_text(row.get(target_column))
        context = _cell_to_text(row.get(context_column)) if context_column else ""

        issues.extend(_check_protected_terms(row_index, source, target, context, rules))
        issues.extend(_check_forbidden_terms(row_index, source, target, rules))
        issues.extend(_check_required_terms(row_index, source, target, rules))
        issues.extend(_check_variables(row_index, source, target, rules))
        issues.extend(_check_english_case(row_index, source, target, rules))
        issues.extend(_check_ui_length(row_index, source, target, rules))
        issues.extend(_check_machine_translation_traces(row_index, source, target, rules))

    issues.extend(_check_script_consistency(dataframe, target_column, rules))
    issues.extend(_check_duplicate_translations(dataframe, source_column, target_column))

    summary = _summarize_issues(issues)
    return {
        "risk_level": summary["risk_level"],
        "summary": summary,
        "columns": {"source": source_column, "target": target_column, "context": context_column},
        "config": _public_config(customer_id, rules_bundle, rules),
        "issues": issues,
    }


def load_rules_bundle(rules_path: Path | None = None, rules_override: dict[str, Any] | None = None) -> dict[str, Any]:
    """Load rules from an external rules.json path or an API-provided override."""

    if rules_override is not None:
        return rules_override

    path = rules_path or Path(__file__).with_name("rules.json")
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_customer_rules(rules_bundle: dict[str, Any], customer_id: str = "default") -> dict[str, Any]:
    """Resolve customer-specific rules, including optional inheritance from another customer."""

    customers = rules_bundle.get("customers", {})
    if customer_id not in customers:
        customer_id = "default"

    customer_rules = copy.deepcopy(customers.get(customer_id, {}))
    parent_id = customer_rules.pop("inherits", None)
    if parent_id:
        parent_rules = resolve_customer_rules(rules_bundle, str(parent_id))
        return _deep_merge(parent_rules, customer_rules)
    return customer_rules


def available_customers(rules_path: Path | None = None) -> list[str]:
    bundle = load_rules_bundle(rules_path)
    return sorted(str(customer) for customer in bundle.get("customers", {}))


def qa_result_to_csv(qa_result: dict[str, Any]) -> str:
    """Convert structured QA issues into a CSV report string."""

    output = StringIO()
    pd.DataFrame(qa_result.get("issues", [])).to_csv(output, index=False)
    return output.getvalue()


def _check_protected_terms(row_index: int, source: str, target: str, context: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for rule in rules.get("protected_terms", []):
        term = str(rule.get("term", ""))
        if not term or not _contains_case_insensitive(source, term):
            continue
        if not rule.get("preserve_english", True) or not _rule_applies(rule, context):
            continue
        if term not in target:
            issues.append(
                _issue(
                    rule_type="terminology",
                    risk_level=_normalize_risk(rule.get("severity", "medium")),
                    row_index=row_index,
                    message=f"Protected term '{term}' must remain unchanged in the target text.",
                    source=source,
                    target=target,
                    expected=term,
                    actual=target,
                )
            )
    return issues


def _check_forbidden_terms(row_index: int, source: str, target: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for rule in rules.get("forbidden_terms", []):
        term = str(rule.get("term", ""))
        if term and term in target:
            issues.append(
                _issue(
                    rule_type="terminology",
                    risk_level=_normalize_risk(rule.get("severity", "medium")),
                    row_index=row_index,
                    message=f"Forbidden term '{term}' appears in the target text.",
                    source=source,
                    target=target,
                    expected="Do not use forbidden term",
                    actual=term,
                )
            )
    return issues


def _check_required_terms(row_index: int, source: str, target: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for rule in rules.get("required_terms", []):
        source_term = str(rule.get("source_term", "")).strip()
        target_term = str(rule.get("target_term", "")).strip()
        if not source_term or not target_term or not _contains_case_insensitive(source, source_term):
            continue

        match_mode = str(rule.get("match_mode", "substring")).strip().lower()
        if match_mode == "exact":
            is_match = target.strip() == target_term
        else:
            is_match = _contains_case_insensitive(target, target_term)

        if not is_match:
            issues.append(
                _issue(
                    rule_type="terminology",
                    risk_level=_normalize_risk(rule.get("severity", "medium")),
                    row_index=row_index,
                    message=f"Required target term '{target_term}' is missing for source term '{source_term}'.",
                    source=source,
                    target=target,
                    expected=target_term,
                    actual=target,
                )
            )
    return issues


def _check_variables(row_index: int, source: str, target: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    source_counts = _variable_counts(source, rules)
    target_counts = _variable_counts(target, rules)

    for variable, expected_count in source_counts.items():
        actual_count = target_counts.get(variable, 0)
        if actual_count != expected_count:
            issues.append(
                _issue(
                    rule_type="variable",
                    risk_level="high",
                    row_index=row_index,
                    message=f"Variable '{variable}' count changed or variable is missing.",
                    source=source,
                    target=target,
                    expected=f"{variable} x{expected_count}",
                    actual=f"{variable} x{actual_count}",
                )
            )

    for variable in sorted(target_counts.keys() - source_counts.keys()):
        issues.append(
            _issue(
                rule_type="variable",
                risk_level="medium",
                row_index=row_index,
                message=f"Unexpected variable '{variable}' appears in the target text.",
                source=source,
                target=target,
                expected="No extra variable",
                actual=variable,
            )
        )
    return issues


def _check_english_case(row_index: int, source: str, target: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for rule in rules.get("protected_terms", []):
        term = str(rule.get("term", ""))
        if not term or not _contains_case_insensitive(source, term):
            continue
        if term not in target and _contains_case_insensitive(target, term):
            issues.append(
                _issue(
                    rule_type="consistency",
                    risk_level="low",
                    row_index=row_index,
                    message=f"English casing for term '{term}' is inconsistent.",
                    source=source,
                    target=target,
                    expected=term,
                    actual=_find_case_insensitive(target, term),
                )
            )
    return issues


def _check_ui_length(row_index: int, source: str, target: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    max_ratio = float(rules.get("ui", {}).get("max_target_ratio", 1.5))
    source_length = max(len(source), 1)
    target_length = len(target)
    if target_length > source_length * max_ratio:
        return [
            _issue(
                rule_type="ui_length",
                risk_level="medium",
                row_index=row_index,
                message=f"Target length exceeds {max_ratio:.0%} of source length.",
                source=source,
                target=target,
                expected=f"<= {int(source_length * max_ratio)} chars",
                actual=f"{target_length} chars",
            )
        ]
    return []


def _check_machine_translation_traces(row_index: int, source: str, target: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    mt_rules = rules.get("machine_translation", {})
    issues: list[dict[str, Any]] = []

    overlap = _literal_overlap(source, target)
    threshold = float(mt_rules.get("literal_overlap_threshold", 0.65))
    if overlap >= threshold and len(_english_tokens(source)) >= 3:
        issues.append(
            _issue(
                rule_type="mt_trace",
                risk_level="low",
                row_index=row_index,
                message="Potential over-literal translation: target reuses many source English tokens.",
                source=source,
                target=target,
                expected=f"literal overlap < {threshold:.0%}",
                actual=f"{overlap:.0%}",
            )
        )

    residue_min = int(mt_rules.get("english_residue_min_chars", 3))
    english_residue = _english_residue(target, rules)
    if any(len(token) >= residue_min for token in english_residue):
        issues.append(
            _issue(
                rule_type="mt_trace",
                risk_level="medium",
                row_index=row_index,
                message="Potential English residue detected in the target text.",
                source=source,
                target=target,
                expected="Localized target without unintended English residue",
                actual=" / ".join(english_residue),
            )
        )

    punctuation_repeat = int(mt_rules.get("punctuation_repeat_threshold", 3))
    abnormal = _abnormal_punctuation(target, punctuation_repeat)
    if abnormal:
        issues.append(
            _issue(
                rule_type="mt_trace",
                risk_level="low",
                row_index=row_index,
                message="Potential punctuation anomaly detected.",
                source=source,
                target=target,
                expected=f"No punctuation repeated {punctuation_repeat}+ times",
                actual=abnormal,
            )
        )
    return issues


def _check_script_consistency(dataframe: pd.DataFrame, target_column: str, rules: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for variant_rule in rules.get("script_variants", []):
        variants = [str(variant) for variant in variant_rule.get("variants", [])]
        matches: dict[str, int] = {}
        for row_index, row in dataframe.iterrows():
            target = _cell_to_text(row.get(target_column))
            for variant in variants:
                if variant and variant in target and variant not in matches:
                    matches[variant] = int(row_index)

        if len(matches) > 1:
            issues.append(
                _issue(
                    rule_type="consistency",
                    risk_level="medium",
                    row_index=min(matches.values()),
                    message=f"Mixed Simplified/Traditional variants detected for concept '{variant_rule.get('concept')}'.",
                    source="",
                    target=" / ".join(matches),
                    expected="One consistent script variant",
                    actual=" / ".join(matches),
                )
            )
    return issues


def _check_duplicate_translations(dataframe: pd.DataFrame, source_column: str, target_column: str) -> list[dict[str, Any]]:
    target_rows: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for row_index, row in dataframe.iterrows():
        source = _cell_to_text(row.get(source_column))
        target = _cell_to_text(row.get(target_column)).strip()
        if target:
            target_rows[target].append((int(row_index), source))

    issues: list[dict[str, Any]] = []
    for target, rows in target_rows.items():
        unique_sources = {source for _row_index, source in rows}
        if len(rows) > 1 and len(unique_sources) > 1:
            row_numbers = [str(row_index + 2) for row_index, _source in rows]
            issues.append(
                _issue(
                    rule_type="duplicate",
                    risk_level="medium",
                    row_index=rows[0][0],
                    message="Duplicate target translation is used for different source strings.",
                    source=" / ".join(sorted(unique_sources)[:3]),
                    target=target,
                    expected="Different source strings should be reviewed before sharing one translation",
                    actual=f"Rows {', '.join(row_numbers)}",
                )
            )
    return issues


def _variable_counts(text: str, rules: dict[str, Any]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for variable in rules.get("variables", DEFAULT_VARIABLE_PATTERNS):
        variable = str(variable)
        count = len(re.findall(re.escape(variable), text))
        if count:
            counts[variable] = count
    return counts


def _rule_applies(rule: dict[str, Any], context: str) -> bool:
    contexts = [str(item).lower() for item in rule.get("contexts", [])]
    if not contexts:
        return True
    scene_text = context.lower()
    return bool(scene_text) and any(context_key in scene_text for context_key in contexts)


def _summarize_issues(issues: list[dict[str, Any]]) -> dict[str, Any]:
    counts_by_risk = {"low": 0, "medium": 0, "high": 0}
    counts_by_rule = {rule_type: 0 for rule_type in RULE_TYPES}
    highest_risk: RiskLevel = "low"

    for issue in issues:
        risk = _normalize_risk(issue["risk_level"])
        rule_type = issue["rule_type"]
        counts_by_risk[risk] += 1
        counts_by_rule[rule_type] += 1
        if RISK_ORDER[risk] > RISK_ORDER[highest_risk]:
            highest_risk = risk

    return {"risk_level": highest_risk, "total_issues": len(issues), "by_risk": counts_by_risk, "by_rule": counts_by_rule}


def _issue(
    *,
    rule_type: RuleType,
    risk_level: RiskLevel,
    row_index: int,
    message: str,
    source: str,
    target: str,
    expected: str,
    actual: str,
) -> dict[str, Any]:
    return {
        "rule_type": rule_type,
        "risk_level": risk_level,
        "row_number": row_index + 2,
        "message": message,
        "source": source,
        "target": target,
        "expected": expected,
        "actual": actual,
    }


def _empty_result(risk_level: RiskLevel, message: str, customer_id: str, rules: dict[str, Any]) -> dict[str, Any]:
    issue = _issue(
        rule_type="consistency",
        risk_level=risk_level,
        row_index=-1,
        message=message,
        source="",
        target="",
        expected="source and target columns",
        actual="not detected",
    )
    return {
        "risk_level": risk_level,
        "summary": _summarize_issues([issue]),
        "columns": {"source": None, "target": None, "context": None},
        "config": {"customer_id": customer_id, "terms": _protected_term_names(rules), "variables": list(rules.get("variables", DEFAULT_VARIABLE_PATTERNS))},
        "issues": [issue],
    }


def _public_config(customer_id: str, rules_bundle: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    return {
        "customer_id": customer_id,
        "available_customers": sorted(str(customer) for customer in rules_bundle.get("customers", {})),
        "terms": _protected_term_names(rules),
        "protected_terms": _protected_term_names(rules),
        "forbidden_terms": [rule.get("term") for rule in rules.get("forbidden_terms", [])],
        "required_terms": [rule.get("target_term") for rule in rules.get("required_terms", [])],
        "variables": list(rules.get("variables", DEFAULT_VARIABLE_PATTERNS)),
        "ui": rules.get("ui", {}),
    }


def _protected_term_names(rules: dict[str, Any]) -> list[str]:
    return [str(rule.get("term")) for rule in rules.get("protected_terms", []) if rule.get("term")]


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


def _contains_case_insensitive(text: str, token: str) -> bool:
    return re.search(re.escape(token), text, flags=re.IGNORECASE) is not None


def _find_case_insensitive(text: str, token: str) -> str:
    match = re.search(re.escape(token), text, flags=re.IGNORECASE)
    return match.group(0) if match else ""


def _literal_overlap(source: str, target: str) -> float:
    source_tokens = set(_english_tokens(source))
    if not source_tokens:
        return 0.0
    target_tokens = set(_english_tokens(target))
    return len(source_tokens & target_tokens) / len(source_tokens)


def _english_tokens(text: str) -> list[str]:
    return [token.lower() for token in re.findall(r"[A-Za-z]+", text)]


def _english_residue(text: str, rules: dict[str, Any]) -> list[str]:
    allowed_terms = {term.lower() for term in rules.get("variables", DEFAULT_VARIABLE_PATTERNS)}
    allowed_terms.update(term.lower() for term in _protected_term_names(rules))
    return [token for token in re.findall(r"[A-Za-z]+", text) if token.lower() not in allowed_terms]


def _abnormal_punctuation(text: str, threshold: int) -> str:
    punctuation_chars = re.escape(string.punctuation + "，。！？；：、")
    match = re.search(rf"([{punctuation_chars}])\1{{{threshold - 1},}}", text)
    return match.group(0) if match else ""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _normalize_risk(risk: Any) -> RiskLevel:
    return risk if risk in RISK_ORDER else "medium"
