# QA Validation Notes

## Required Terms Matching (Updated)

Issue observed:
- `已获得免费旋转` was incorrectly flagged as "required term missing" for source containing `Free Spins`.

Root cause:
- Required-term checking used strict equality assumptions in prior validation logic/workflow expectations.

Resolution:
- Required terms now support **substring match** by default.
- If target text **contains** the configured `target_term`, it passes required-term validation.
- Optional `match_mode` is supported in rule config:
  - `substring` (default)
  - `exact`

Examples:
- source: `Free Spins awarded`
- configured required term: `免费旋转`
- target: `已获得免费旋转` ✅ pass (substring)

Compatibility:
- Wild / protected terms logic unchanged.
- Variable checks unchanged.
- Other deterministic QA rules unchanged.


Note: For `match_mode=substring`, validation passes when the target includes required term text.
