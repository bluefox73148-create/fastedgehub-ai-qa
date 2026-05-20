# Dev Journal

---

# 2026-05-20

## Project

FastEdgeHub AI QA

AI-assisted translation QA prototype for localization workflows.

---

## What I Did

### GitHub / Git

- cloned GitHub repository
- learned basic git workflow
- created feature branch
- committed and pushed changes
- created and merged PR
- cleaned merged branches

### Backend

- started FastAPI backend
- fixed ModuleNotFoundError
- learned project root execution

### Frontend

- installed npm dependencies
- fixed Node.js compatibility issues
- started Vite frontend

### QA Engine

- tested TSV upload workflow
- validated terminology rules
- validated variable checks
- validated UI length checks

### Bug Fix

Fixed required_terms false positive issue.

Old logic:

```python
target_term not in target



New logic:

not _contains_case_insensitive(target, target_term)

This enabled substring matching for:

Free Spins
已获得免费旋转
Engineering Concepts Learned
Git Concepts
branch
commit
push
pull request
merge
diff
QA Concepts
false positive
regression testing
rule engine
terminology validation
Engineering Workflow
clean PR
small scoped changes
branch cleanup
validation workflow
Problems Encountered
Node.js version mismatch
npm missing
merge conflicts
codex remote sync issues
GitHub authentication
backend import path issue
Key Realizations
software engineering is mainly workflow and system management
PR is similar to ECN/ECR engineering change process
rules are more important than AI for many QA tasks
repeated practice is necessary
Next Steps
v0.2 Goals
configurable match_mode
whitelist support
ignore rules
customer-specific rules
export QA reports
Personal Notes

Currently still heavily dependent on guided operations.

Many commands are not yet memorized.

Need:

repetition
rebuilding the workflow independently
deeper understanding of git and Python

However:

engineering concepts are starting to form
terminal usage is becoming less intimidating
debugging mindset is improving