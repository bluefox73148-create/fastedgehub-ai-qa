# QA Validation

| 文件 | 是否合理 | 问题 |
|---|---|---|
| normal_translation.tsv | ✘ | Free Spins 被误报 required term missing |
| wild_translated.tsv | ✔ | Wild / 百搭 正确命中 |
| variable_missing.tsv | ✔ | {{amount}} 缺失正确识别 |
| ui_too_long.tsv | ✔ | UI 长度超限正确识别 |
| mt_trace.tsv | ⚠ | Bonus 场景需 context-aware |