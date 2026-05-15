# FastEdgeHub AI Translation QA

AI 翻译 QA 网站项目初始化骨架，面向翻译文件上传、自动质量检查与 QA 报告生成场景。

## 技术栈

- **前端**：React、Vite、TypeScript、Tailwind CSS
- **后端**：Python、FastAPI、Uvicorn、pandas、openpyxl
- **部署**：Docker Compose
- **文件类型规划**：Excel (`.xlsx`) / CSV (`.csv`) / TSV (`.tsv`)

## 已初始化能力

- 项目目录结构
- React + Tailwind CSS 前端骨架
- FastAPI 后端骨架
- Docker Compose 本地开发编排
- Excel / CSV / TSV 上传解析接口
- 上传失败提示和后端基础错误处理
- 可配置 QA 规则引擎，支持默认 rules.json、外部 `QA_RULES_PATH` 和前端临时规则覆盖
- 支持不同客户规则配置和继承
- 术语检查：`protected_terms`、`forbidden_terms`、`required_terms`
- 变量检查：`%s`、`%d`、`{{amount}}`、`{0}`、`<GO>`
- UI 长度检查：译文长度超过 source 150% 时提示风险
- 重复翻译检测和机器翻译痕迹检测（过度直译、英文残留、标点异常）
- 简繁体/术语一致性检查和英文大小写一致性检查
- 结构化 JSON QA 结果和 low / medium / high 风险等级
- QA 报告导出：JSON / CSV
- AI Review：独立分析翻译自然度、机器翻译痕迹、语义偏差和上下文一致性，支持 OpenAI API 与本地 Ollama
- `.env.example`、`requirements.txt`、`package.json`

## 项目结构

```text
.
├── backend/
│   ├── Dockerfile
│   └── app/
│       ├── __init__.py
│       ├── ai_review.py
│       ├── config.py
│       ├── file_parser.py
│       ├── main.py
│       ├── qa_engine.py
│       ├── rules.json
│       └── term_rules.json
├── frontend/
│   ├── Dockerfile
│   ├── index.html
│   ├── package.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   ├── tsconfig.json
│   └── src/
│       ├── App.tsx
│       ├── index.css
│       ├── main.tsx
│       └── vite-env.d.ts
├── .env.example
├── docs/
│   ├── demo-qa-report.csv
│   ├── demo-qa-report.json
│   ├── demo-rules.json
│   └── postman_collection.json
├── samples/
│   ├── mt_trace.tsv
│   ├── normal_translation.tsv
│   ├── qa_mixed_cases.tsv
│   ├── ui_too_long.tsv
│   ├── variable_missing.tsv
│   └── wild_translated.tsv
├── tests/
│   ├── test_api.py
│   └── test_qa_engine.py
├── docker-compose.yml
├── package.json
├── README.md
└── requirements.txt
```

## 环境准备

建议版本：

- Python 3.12+
- Node.js 20+
- Docker / Docker Compose（如果使用容器启动）

复制环境变量示例：

```bash
cp .env.example .env
```

`.env.example` 已提供前端 API 地址、后端端口、CORS、上传大小、可选 `QA_RULES_PATH` 外部规则文件路径，以及 AI Review 的 OpenAI / Ollama 配置。

## 本地开发命令

### 安装依赖

后端：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

前端：

```bash
npm --prefix frontend install
```

也可以使用根目录脚本：

```bash
npm run install:backend
npm run install:frontend
```

### 直接运行后端

以下命令均在仓库根目录执行：

```bash
source .venv/bin/activate
python -m backend.app.main
```

或：

```bash
source .venv/bin/activate
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

根目录脚本：

```bash
npm run dev:backend
```

后端默认访问地址：

- API：http://localhost:8000
- API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health

### 直接运行前端

```bash
npm --prefix frontend run dev
```

或使用根目录脚本：

```bash
npm run dev:frontend
```

前端默认访问地址：http://localhost:5173

## 自动测试

项目包含 pytest 自动测试：

- `tests/test_qa_engine.py`：规则引擎测试，覆盖正常翻译、Wild 被翻译、变量缺失、UI 超长和机器翻译痕迹。
- `tests/test_api.py`：FastAPI API 测试，覆盖 `/health`、`/upload`、`/qa/check`、`/qa/rules`、`/qa/check/export` 和 `/ai/review`。
- `tests/test_ai_review.py`：AI Review 测试，验证本地 heuristic 输出和 OpenAI 缺少 API key 时的配置提示。

本地运行：

```bash
source .venv/bin/activate
pytest
```

或使用根目录脚本：

```bash
npm run test
npm run test:backend
```

如果是全新环境，请先安装后端测试依赖：

```bash
python -m pip install -r requirements.txt
```

## 测试数据与 Demo 文件

`samples/` 提供以下 TSV 测试数据：

| 文件 | 用途 | 预期 |
| --- | --- | --- |
| `samples/normal_translation.tsv` | 正常翻译 | 无 QA 风险 |
| `samples/wild_translated.tsv` | Wild 被翻译为中文 | terminology high |
| `samples/variable_missing.tsv` | `{{amount}}` 缺失 | variable high |
| `samples/ui_too_long.tsv` | 译文超过 source 150% | ui_length medium |
| `samples/mt_trace.tsv` | 过度直译、英文残留、标点异常 | mt_trace low/medium |
| `samples/qa_mixed_cases.tsv` | 混合问题集合 | 用于 API、导出和 Postman 演示 |

Demo 配置与报告：

- `docs/demo-rules.json`：可用于 `QA_RULES_PATH` 或前端规则配置页面的 demo 规则文件。
- `docs/demo-qa-report.json`：demo JSON QA 报告。
- `docs/demo-qa-report.csv`：demo CSV QA 报告。
- `docs/postman_collection.json`：Postman collection 示例。

## Docker 启动命令

```bash
cp .env.example .env
docker compose up --build
```

后台启动：

```bash
docker compose up --build -d
```

停止服务：

```bash
docker compose down
```

Docker 启动后：

- 前端：http://localhost:5173
- 后端：http://localhost:8000
- API 文档：http://localhost:8000/docs

## API 接口

- `GET /health`：服务健康检查
- `POST /upload`：上传 `.xlsx` / `.csv` / `.tsv` 文件并返回文件名、文件类型、总行数、列名和前 5 行预览
- `POST /qa/check`：上传文件、解析表格并运行客户 QA 规则，返回结构化 JSON 检测结果；表单字段支持 `customer_id` 和可选 `rules_json`
- `POST /qa/check/export`：上传文件并导出 QA 报告，表单字段 `export_format=json|csv`
- `GET /qa/rules`：列出当前 rules.json 中可用客户
- `GET /qa/rules/{customer_id}`：查看指定客户规则；`include_all=true` 返回完整 rules.json
- `POST /ai/review`：上传文件并运行独立 AI Review；表单字段 `provider=heuristic|openai|ollama`
- `POST /api/qa/upload`：兼容初始脚手架的上传接口别名
- `GET /upload/supported-types`：查看当前支持的上传扩展名

## 测试上传功能

### 前端测试

1. 启动后端和前端。
2. 打开 http://localhost:5173。
3. 选择 `.xlsx`、`.csv` 或 `.tsv` 文件。
4. 点击“上传并检测 QA”。
5. 页面会显示文件名、文件类型、总行数、列名、前 5 行预览和 QA 检测结果。
6. 如果上传失败，页面会显示后端返回的错误提示，例如文件格式不支持、空文件或解析失败。

### API 可访问性检查

先确认后端服务可访问：

```bash
curl http://localhost:8000/health
```

再创建一个最小 TSV 文件并上传：

```bash
printf 'source\ttarget\nHello\t你好\nBye\t再见\n' > /tmp/sample.tsv
curl -X POST http://localhost:8000/upload \
  -F "file=@/tmp/sample.tsv"
```

响应示例：

```json
{
  "filename": "sample.tsv",
  "file_type": "tsv",
  "total_rows": 2,
  "columns": ["source", "target"],
  "preview": [
    {"source": "Hello", "target": "你好"},
    {"source": "Bye", "target": "再见"}
  ]
}
```

### 错误处理测试

不支持的文件格式：

```bash
printf 'hello' > /tmp/sample.txt
curl -X POST http://localhost:8000/upload \
  -F "file=@/tmp/sample.txt"
```

空文件：

```bash
: > /tmp/empty.csv
curl -X POST http://localhost:8000/upload \
  -F "file=@/tmp/empty.csv"
```

伪造或损坏的 Excel 文件：

```bash
printf 'not really xlsx' > /tmp/broken.xlsx
curl -X POST http://localhost:8000/upload \
  -F "file=@/tmp/broken.xlsx"
```

## QA 规则引擎

默认规则库位于 `backend/app/rules.json`。也可以通过环境变量 `QA_RULES_PATH=/path/to/rules.json` 指向外部规则文件，或在前端“规则配置”页面粘贴完整 rules.json，作为本次上传检测的临时覆盖规则。

规则文件支持多客户配置：

- `customers.default`：默认客户规则。
- `customers.<customer_id>`：客户专属规则。
- `inherits`：客户规则继承另一个客户规则，再覆盖差异字段。

当前规则类型：

- `protected_terms`：受保护术语，例如 `Wild` 不允许翻译、`Bonus` 在指定场景保留英文、`Scatter` 可配置。
- `forbidden_terms`：译文中禁止出现的词。
- `required_terms`：源文命中特定词时，译文必须包含指定译法。
- `variables`：检查 `%s`、`%d`、`{{amount}}`、`{0}`、`<GO>` 是否丢失、数量变化或被额外添加。
- `ui.max_target_ratio`：UI 长度检查，默认译文长度不能超过 source 的 150%。
- `script_variants`：检查同一概念是否混用简体/繁体。
- `machine_translation`：检查过度直译、英文残留和标点异常。
- 重复翻译检测：相同 target 被用于多个不同 source 时返回风险。

QA 接口会自动识别 `source` / `target` / `context` 列；如果未识别源文和译文表头，会默认使用前两列作为源文和译文。

### QA API 测试

```bash
printf 'source	target	context\nWild bonus %s	百搭奖励 %s	game\nWin {{amount}} <GO>	赢得金额 <GO>	reward\nScatter pays {0}	scatter 支付 {0}	game\n' > /tmp/qa-sample.tsv
curl -X POST http://localhost:8000/qa/check \
  -F "file=@/tmp/qa-sample.tsv" \
  -F "customer_id=default"
```

响应会包含 `file` 和 `qa` 两部分，其中 `qa` 示例结构如下：

```json
{
  "risk_level": "high",
  "summary": {
    "risk_level": "high",
    "total_issues": 1,
    "by_risk": {"low": 0, "medium": 0, "high": 1},
    "by_rule": {"terminology": 1, "variable": 0, "consistency": 0}
  },
  "columns": {"source": "source", "target": "target", "context": "context"},
  "config": {"terms": ["Wild", "Bonus", "Scatter"], "variables": ["%s", "%d", "{{amount}}", "{0}", "<GO>"]},
  "issues": [
    {
      "rule_type": "terminology",
      "risk_level": "high",
      "row_number": 2,
      "message": "Term 'Wild' must remain in English in the target text.",
      "expected": "Wild",
      "actual": "百搭奖励 %s"
    }
  ]
}
```

前端上传后会展示文件解析结果和 QA 检测结果页面，包括整体风险等级、问题统计、启用规则和结构化问题列表。

### 导出 QA 报告

导出 JSON：

```bash
curl -X POST http://localhost:8000/qa/check/export \
  -F "file=@/tmp/qa-sample.tsv" \
  -F "customer_id=default" \
  -F "export_format=json" \
  -o qa-report.json
```

导出 CSV：

```bash
curl -X POST http://localhost:8000/qa/check/export \
  -F "file=@/tmp/qa-sample.tsv" \
  -F "customer_id=default" \
  -F "export_format=csv" \
  -o qa-report.csv
```


### Curl 示例合集

上传正常翻译样本：

```bash
curl -X POST http://localhost:8000/qa/check \
  -F "file=@samples/normal_translation.tsv" \
  -F "customer_id=default"
```

检测 Wild 被翻译：

```bash
curl -X POST http://localhost:8000/qa/check \
  -F "file=@samples/wild_translated.tsv" \
  -F "customer_id=default"
```

检测变量缺失：

```bash
curl -X POST http://localhost:8000/qa/check \
  -F "file=@samples/variable_missing.tsv" \
  -F "customer_id=default"
```

使用 demo 外部规则文件：

```bash
QA_RULES_JSON=$(cat docs/demo-rules.json)
curl -X POST http://localhost:8000/qa/check \
  -F "file=@samples/qa_mixed_cases.tsv" \
  -F "customer_id=demo" \
  -F "rules_json=${QA_RULES_JSON}"
```

### Postman 示例

1. 打开 Postman。
2. 选择 **Import**。
3. 导入 `docs/postman_collection.json`。
4. 将 collection 变量 `sampleFile` 修改为本机 `samples/qa_mixed_cases.tsv` 的绝对路径。
5. 依次运行 `Health Check`、`Upload Preview`、`QA Check`、`Export QA CSV`、`AI Review`。

Postman 的 `QA Check` 请求使用 `multipart/form-data`：

| Key | Type | Value |
| --- | --- | --- |
| `file` | File | `samples/qa_mixed_cases.tsv` |
| `customer_id` | Text | `default` |

如需测试临时规则覆盖，可再添加：

| Key | Type | Value |
| --- | --- | --- |
| `rules_json` | Text | `docs/demo-rules.json` 文件内容 |

### 前端规则配置页面

前端顶部提供“规则配置”页面，可选择客户、加载当前后端 rules.json，也可以粘贴完整外部 rules.json 作为临时规则覆盖。上传检测时会把当前客户和临时规则一起提交给 `/qa/check`。

## AI Review 模块

AI Review 与确定性 QA 规则引擎解耦：`/qa/check` 仍返回规则检测结果，`/ai/review` 单独返回 AI 分析结果。AI Review 输出包含：

- `suggestions`：逐条建议，包含 `row_number`、`category`、`message` 和 `suggestion`。
- `confidence`：每条建议和整体摘要的置信度，范围 0-1。
- `severity`：`low` / `medium` / `high`。

支持的分析维度：

- 翻译自然度分析
- 机器翻译痕迹分析
- 语义偏差分析
- 上下文一致性分析

Provider 配置：

```bash
# 本地启发式分析，无需外部服务
AI_REVIEW_PROVIDER=heuristic

# OpenAI API
AI_REVIEW_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini
OPENAI_BASE_URL=https://api.openai.com/v1

# 本地 Ollama
AI_REVIEW_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.1
```

AI Review curl 示例：

```bash
curl -X POST http://localhost:8000/ai/review \
  -F "file=@samples/mt_trace.tsv" \
  -F "provider=heuristic"
```

OpenAI 示例：

```bash
curl -X POST http://localhost:8000/ai/review \
  -F "file=@samples/qa_mixed_cases.tsv" \
  -F "provider=openai"
```

Ollama 示例：

```bash
ollama serve
ollama pull llama3.1
curl -X POST http://localhost:8000/ai/review \
  -F "file=@samples/qa_mixed_cases.tsv" \
  -F "provider=ollama"
```

前端在 QA 检测结果下方提供 “AI Review 面板”，可选择 Local heuristic、OpenAI API 或 Ollama local，并独立展示 AI 建议。

## 后续迭代计划

1. 翻译字段映射与校验规则配置
2. 术语库管理与术语一致性检查
3. 变量、占位符、标签完整性检查
4. 简繁体一致性与目标语言规范检查
5. QA 报告导出
