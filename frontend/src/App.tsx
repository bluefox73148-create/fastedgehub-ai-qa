import type { ChangeEvent, FormEvent } from "react";
import { useEffect, useMemo, useState } from "react";

type UploadResult = {
  filename: string;
  file_type: string;
  total_rows: number;
  columns: string[];
  preview: Record<string, string | number | boolean | null>[];
};

type QaIssue = {
  rule_type:
    | "terminology"
    | "variable"
    | "consistency"
    | "ui_length"
    | "duplicate"
    | "mt_trace";
  risk_level: "low" | "medium" | "high";
  row_number: number;
  message: string;
  source: string;
  target: string;
  expected: string;
  actual: string;
};

type QaResult = {
  risk_level: "low" | "medium" | "high";
  summary: {
    risk_level: "low" | "medium" | "high";
    total_issues: number;
    by_risk: Record<"low" | "medium" | "high", number>;
    by_rule: Record<string, number>;
  };
  columns: {
    source: string | null;
    target: string | null;
    context: string | null;
  };
  config: {
    customer_id: string;
    available_customers: string[];
    terms: string[];
    protected_terms: string[];
    forbidden_terms: string[];
    required_terms: string[];
    variables: string[];
    ui: { max_target_ratio?: number };
  };
  issues: QaIssue[];
};

type QaCheckResponse = {
  file: UploadResult;
  qa: QaResult;
};

type AIReviewSuggestion = {
  row_number: number;
  category: string;
  severity: "low" | "medium" | "high";
  confidence: number;
  message: string;
  suggestion: string;
};

type AIReviewResult = {
  provider: string;
  model: string;
  summary: {
    severity: "low" | "medium" | "high";
    confidence: number;
    suggestions_count: number;
  };
  suggestions: AIReviewSuggestion[];
};

type AIReviewResponse = {
  file: UploadResult;
  ai_review: AIReviewResult;
};

const features = [
  "客户规则配置",
  "术语检查",
  "变量检查",
  "UI 长度检查",
  "重复翻译检测",
  "机器翻译痕迹检测",
];
const riskStyles = {
  low: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  medium: "bg-amber-100 text-amber-800 ring-amber-200",
  high: "bg-red-100 text-red-800 ring-red-200",
};

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export function App() {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [qaResult, setQaResult] = useState<QaResult | null>(null);
  const [aiReview, setAiReview] = useState<AIReviewResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isReviewing, setIsReviewing] = useState(false);
  const [aiProvider, setAiProvider] = useState<
    "heuristic" | "openai" | "ollama"
  >("heuristic");
  const [customerId, setCustomerId] = useState("default");
  const [customers, setCustomers] = useState<string[]>(["default"]);
  const [rulesJson, setRulesJson] = useState("");
  const [rulesError, setRulesError] = useState<string | null>(null);
  const [activePanel, setActivePanel] = useState<"upload" | "rules">("upload");

  const canUpload = useMemo(
    () => Boolean(selectedFile) && !isUploading && !rulesError,
    [selectedFile, isUploading, rulesError],
  );

  useEffect(() => {
    fetch(`${apiBaseUrl}/qa/rules`)
      .then((response) => response.json())
      .then((payload: { customers?: string[] }) => {
        if (payload.customers?.length) {
          setCustomers(payload.customers);
          setCustomerId(payload.customers[0]);
        }
      })
      .catch(() => undefined);
  }, []);

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    setSelectedFile(event.target.files?.[0] ?? null);
    setResult(null);
    setQaResult(null);
    setAiReview(null);
    setError(null);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!selectedFile) {
      setError("请先选择 .xlsx、.csv 或 .tsv 文件。");
      return;
    }

    // FastAPI expects the multipart field name to be `file`.
    const formData = new FormData();
    formData.append("file", selectedFile);
    formData.append("customer_id", customerId);
    if (rulesJson.trim()) {
      formData.append("rules_json", rulesJson);
    }

    setIsUploading(true);
    setError(null);

    try {
      const response = await fetch(`${apiBaseUrl}/qa/check`, {
        method: "POST",
        body: formData,
      });

      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as {
          detail?: string;
        } | null;
        throw new Error(
          payload?.detail ?? `上传或 QA 检测失败：HTTP ${response.status}`,
        );
      }

      const payload = (await response.json()) as QaCheckResponse;
      setResult(payload.file);
      setQaResult(payload.qa);
      setAiReview(null);
    } catch (uploadError) {
      setResult(null);
      setQaResult(null);
      setAiReview(null);
      setError(
        uploadError instanceof Error
          ? uploadError.message
          : "上传或 QA 检测失败，请稍后重试。",
      );
    } finally {
      setIsUploading(false);
    }
  }

  function handleRulesJsonChange(value: string) {
    setRulesJson(value);
    if (!value.trim()) {
      setRulesError(null);
      return;
    }
    try {
      JSON.parse(value);
      setRulesError(null);
    } catch (parseError) {
      setRulesError(
        parseError instanceof Error
          ? parseError.message
          : "rules JSON 格式错误",
      );
    }
  }

  async function loadCustomerRules() {
    try {
      const response = await fetch(
        `${apiBaseUrl}/qa/rules/${customerId}?include_all=true`,
      );
      if (!response.ok) {
        throw new Error(`读取规则失败：HTTP ${response.status}`);
      }
      setRulesJson(JSON.stringify(await response.json(), null, 2));
      setRulesError(null);
    } catch (loadError) {
      setRulesError(
        loadError instanceof Error ? loadError.message : "读取规则失败",
      );
    }
  }

  async function runAIReview() {
    if (!selectedFile) {
      setError("请先选择文件，再运行 AI Review。");
      return;
    }

    const formData = new FormData();
    formData.append("file", selectedFile);
    formData.append("provider", aiProvider);

    setIsReviewing(true);
    setError(null);
    try {
      const response = await fetch(`${apiBaseUrl}/ai/review`, {
        method: "POST",
        body: formData,
      });
      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as {
          detail?: string;
        } | null;
        throw new Error(
          payload?.detail ?? `AI Review 失败：HTTP ${response.status}`,
        );
      }
      const payload = (await response.json()) as AIReviewResponse;
      setAiReview(payload.ai_review);
    } catch (reviewError) {
      setAiReview(null);
      setError(
        reviewError instanceof Error
          ? reviewError.message
          : "AI Review 失败，请稍后重试。",
      );
    } finally {
      setIsReviewing(false);
    }
  }

  async function exportReport(format: "json" | "csv") {
    if (!selectedFile) {
      setError("请先选择文件并完成 QA 检测。");
      return;
    }

    const formData = new FormData();
    formData.append("file", selectedFile);
    formData.append("customer_id", customerId);
    formData.append("export_format", format);
    if (rulesJson.trim()) {
      formData.append("rules_json", rulesJson);
    }

    const response = await fetch(`${apiBaseUrl}/qa/check/export`, {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      const payload = (await response.json().catch(() => null)) as {
        detail?: string;
      } | null;
      setError(payload?.detail ?? `导出失败：HTTP ${response.status}`);
      return;
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `qa-report.${format}`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <main className="min-h-screen bg-slate-50 px-6 py-10 text-slate-900">
      <section className="mx-auto max-w-6xl rounded-3xl bg-white p-8 shadow-sm ring-1 ring-slate-200">
        <p className="mb-3 text-sm font-semibold uppercase tracking-[0.3em] text-cyan-600">
          FastEdgeHub AI QA
        </p>
        <div className="mb-6 flex gap-3">
          <button
            className={`rounded-full px-4 py-2 text-sm font-semibold ${activePanel === "upload" ? "bg-cyan-600 text-white" : "bg-slate-100 text-slate-600"}`}
            onClick={() => setActivePanel("upload")}
            type="button"
          >
            上传检测
          </button>
          <button
            className={`rounded-full px-4 py-2 text-sm font-semibold ${activePanel === "rules" ? "bg-cyan-600 text-white" : "bg-slate-100 text-slate-600"}`}
            onClick={() => setActivePanel("rules")}
            type="button"
          >
            规则配置
          </button>
        </div>

        {activePanel === "rules" ? (
          <RulesConfigPanel
            customerId={customerId}
            customers={customers}
            rulesJson={rulesJson}
            rulesError={rulesError}
            onCustomerChange={setCustomerId}
            onLoadRules={loadCustomerRules}
            onRulesJsonChange={handleRulesJsonChange}
          />
        ) : null}

        <div className="grid gap-8 lg:grid-cols-[1.1fr_0.9fr] lg:items-start">
          <div>
            <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">
              AI 翻译 QA 检测
            </h1>
            <p className="mt-5 text-lg leading-8 text-slate-600">
              上传 Excel、CSV 或 TSV 翻译表，系统会解析文件并执行第一阶段 QA
              规则：术语保护、变量完整性、UI
              长度、重复翻译、机器翻译痕迹和一致性检查。
            </p>

            <div className="mt-8 grid gap-4 sm:grid-cols-2">
              {features.map((feature) => (
                <div
                  key={feature}
                  className="rounded-2xl border border-slate-200 bg-slate-50 p-5"
                >
                  <p className="text-base font-semibold text-slate-800">
                    {feature}
                  </p>
                  <p className="mt-2 text-sm text-slate-500">
                    当前阶段返回结构化 JSON 风险检测结果。
                  </p>
                </div>
              ))}
            </div>
          </div>

          <form
            className="rounded-2xl border border-cyan-200 bg-cyan-50 p-6"
            onSubmit={handleSubmit}
          >
            <label
              className="block text-sm font-medium text-cyan-950"
              htmlFor="translation-file"
            >
              选择翻译文件
            </label>
            <input
              id="translation-file"
              className="mt-3 block w-full rounded-lg border border-cyan-200 bg-white p-3 text-sm text-slate-700"
              type="file"
              accept=".xlsx,.csv,.tsv"
              onChange={handleFileChange}
            />
            <p className="mt-3 text-xs text-cyan-800">
              建议表头包含 source / target /
              context；未命中时默认前两列为源文和译文。
            </p>

            <label
              className="mt-4 block text-sm font-medium text-cyan-950"
              htmlFor="customer-id"
            >
              客户规则
            </label>
            <select
              id="customer-id"
              className="mt-2 block w-full rounded-lg border border-cyan-200 bg-white p-3 text-sm text-slate-700"
              value={customerId}
              onChange={(event) => setCustomerId(event.target.value)}
            >
              {customers.map((customer) => (
                <option key={customer} value={customer}>
                  {customer}
                </option>
              ))}
            </select>

            <button
              className="mt-5 w-full rounded-xl bg-cyan-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-cyan-700 disabled:cursor-not-allowed disabled:bg-cyan-300"
              disabled={!canUpload}
              type="submit"
            >
              {isUploading ? "检测中..." : "上传并检测 QA"}
            </button>

            {selectedFile ? (
              <p className="mt-4 text-sm text-cyan-900">
                已选择：{selectedFile.name}
              </p>
            ) : null}
            {error ? (
              <p className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">
                {error}
              </p>
            ) : null}
          </form>
        </div>

        {result ? <UploadResultPanel result={result} /> : null}
        {qaResult ? (
          <>
            <AIReviewControls
              provider={aiProvider}
              isReviewing={isReviewing}
              onProviderChange={setAiProvider}
              onRunReview={runAIReview}
            />
            {aiReview ? <AIReviewPanel result={aiReview} /> : null}
            <div className="mt-6 flex flex-wrap gap-3">
              <button
                className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white"
                onClick={() => exportReport("json")}
                type="button"
              >
                导出 JSON 报告
              </button>
              <button
                className="rounded-xl bg-slate-700 px-4 py-2 text-sm font-semibold text-white"
                onClick={() => exportReport("csv")}
                type="button"
              >
                导出 CSV 报告
              </button>
            </div>
            <QaResultPanel result={qaResult} />
          </>
        ) : null}
      </section>
    </main>
  );
}

function AIReviewControls({
  provider,
  isReviewing,
  onProviderChange,
  onRunReview,
}: {
  provider: "heuristic" | "openai" | "ollama";
  isReviewing: boolean;
  onProviderChange: (provider: "heuristic" | "openai" | "ollama") => void;
  onRunReview: () => void;
}) {
  return (
    <section className="mt-10 rounded-2xl border border-indigo-200 bg-indigo-50 p-6">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <h2 className="text-xl font-bold text-indigo-950">AI Review 面板</h2>
          <p className="mt-2 text-sm leading-6 text-indigo-800">
            AI Review
            与规则引擎解耦，独立分析翻译自然度、机器翻译痕迹、语义偏差和上下文一致性。
          </p>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <label
            className="text-sm font-medium text-indigo-950"
            htmlFor="ai-provider"
          >
            AI Provider
            <select
              id="ai-provider"
              className="mt-2 block rounded-lg border border-indigo-200 bg-white p-3 text-sm text-slate-700"
              value={provider}
              onChange={(event) =>
                onProviderChange(
                  event.target.value as "heuristic" | "openai" | "ollama",
                )
              }
            >
              <option value="heuristic">Local heuristic</option>
              <option value="openai">OpenAI API</option>
              <option value="ollama">Ollama local</option>
            </select>
          </label>
          <button
            className="rounded-xl bg-indigo-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-indigo-300"
            disabled={isReviewing}
            onClick={onRunReview}
            type="button"
          >
            {isReviewing ? "AI 分析中..." : "运行 AI Review"}
          </button>
        </div>
      </div>
    </section>
  );
}

function AIReviewPanel({ result }: { result: AIReviewResult }) {
  return (
    <section className="mt-6 rounded-2xl border border-indigo-200 bg-white p-6 shadow-sm">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">AI Review 结果</h2>
          <p className="mt-2 text-sm text-slate-500">
            Provider：{result.provider}，模型：{result.model}，平均置信度：
            {Math.round(result.summary.confidence * 100)}%
          </p>
        </div>
        <span
          className={`rounded-full px-4 py-2 text-sm font-semibold ring-1 ${riskStyles[result.summary.severity]}`}
        >
          AI 严重度：{result.summary.severity}
        </span>
      </div>

      <div className="mt-6">
        {result.suggestions.length === 0 ? (
          <p className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-700">
            AI Review 未返回额外建议。
          </p>
        ) : (
          <div className="grid gap-4">
            {result.suggestions.map((item, index) => (
              <article
                key={`${item.row_number}-${item.category}-${index}`}
                className="rounded-xl bg-slate-50 p-4 ring-1 ring-slate-200"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-white px-3 py-1 text-xs font-semibold text-slate-600 ring-1 ring-slate-200">
                    行 {item.row_number}
                  </span>
                  <span className="rounded-full bg-indigo-100 px-3 py-1 text-xs font-semibold text-indigo-800">
                    {item.category}
                  </span>
                  <span
                    className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 ${riskStyles[item.severity]}`}
                  >
                    {item.severity}
                  </span>
                  <span className="text-xs text-slate-500">
                    confidence {Math.round(item.confidence * 100)}%
                  </span>
                </div>
                <p className="mt-3 text-sm text-slate-700">{item.message}</p>
                <p className="mt-2 text-sm font-medium text-slate-900">
                  建议：{item.suggestion}
                </p>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

function RulesConfigPanel({
  customerId,
  customers,
  rulesJson,
  rulesError,
  onCustomerChange,
  onLoadRules,
  onRulesJsonChange,
}: {
  customerId: string;
  customers: string[];
  rulesJson: string;
  rulesError: string | null;
  onCustomerChange: (customerId: string) => void;
  onLoadRules: () => void;
  onRulesJsonChange: (value: string) => void;
}) {
  return (
    <section className="mb-8 rounded-2xl border border-slate-200 bg-slate-50 p-6">
      <div className="grid gap-4 lg:grid-cols-[0.4fr_0.6fr]">
        <div>
          <h2 className="text-xl font-bold text-slate-900">规则配置页面</h2>
          <p className="mt-2 text-sm leading-6 text-slate-600">
            支持外部
            rules.json、不同客户规则、protected_terms、forbidden_terms、required_terms、UI
            长度、重复翻译和机器翻译痕迹规则。
          </p>
          <label
            className="mt-4 block text-sm font-medium text-slate-700"
            htmlFor="rules-customer"
          >
            当前客户
          </label>
          <select
            id="rules-customer"
            className="mt-2 block w-full rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-700"
            value={customerId}
            onChange={(event) => onCustomerChange(event.target.value)}
          >
            {customers.map((customer) => (
              <option key={customer} value={customer}>
                {customer}
              </option>
            ))}
          </select>
          <button
            className="mt-4 rounded-xl bg-cyan-600 px-4 py-2 text-sm font-semibold text-white"
            onClick={onLoadRules}
            type="button"
          >
            加载当前 rules.json
          </button>
        </div>
        <div>
          <label
            className="block text-sm font-medium text-slate-700"
            htmlFor="rules-json"
          >
            外部 rules.json 覆盖（可选）
          </label>
          <textarea
            id="rules-json"
            className="mt-2 min-h-72 w-full rounded-xl border border-slate-200 bg-white p-4 font-mono text-xs text-slate-700"
            placeholder='粘贴完整 rules.json，例如 { "customers": { "default": { "protected_terms": [] } } }'
            value={rulesJson}
            onChange={(event) => onRulesJsonChange(event.target.value)}
          />
          {rulesError ? (
            <p className="mt-2 rounded-lg bg-red-50 p-3 text-sm text-red-700">
              {rulesError}
            </p>
          ) : null}
          <p className="mt-2 text-xs text-slate-500">
            留空时使用后端当前
            rules.json；填写后会随上传请求提交为临时规则覆盖。
          </p>
        </div>
      </div>
    </section>
  );
}

function UploadResultPanel({ result }: { result: UploadResult }) {
  return (
    <section className="mt-10 rounded-2xl border border-slate-200 bg-slate-50 p-6">
      <div className="grid gap-4 md:grid-cols-3">
        <Metric label="文件名" value={result.filename} />
        <Metric label="文件类型" value={result.file_type} />
        <Metric label="总行数" value={String(result.total_rows)} />
      </div>

      <div className="mt-6">
        <h2 className="text-lg font-semibold text-slate-900">列名</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {result.columns.map((column) => (
            <span
              key={column}
              className="rounded-full bg-white px-3 py-1 text-sm text-slate-700 ring-1 ring-slate-200"
            >
              {column}
            </span>
          ))}
        </div>
      </div>

      <div className="mt-6 overflow-x-auto">
        <h2 className="mb-3 text-lg font-semibold text-slate-900">
          前 5 行预览
        </h2>
        <table className="min-w-full border-separate border-spacing-0 overflow-hidden rounded-xl bg-white text-sm">
          <thead className="bg-slate-100 text-left text-slate-700">
            <tr>
              {result.columns.map((column) => (
                <th
                  key={column}
                  className="border-b border-slate-200 px-4 py-3 font-semibold"
                >
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {result.preview.map((row, rowIndex) => (
              <tr key={rowIndex} className="odd:bg-white even:bg-slate-50">
                {result.columns.map((column) => (
                  <td
                    key={column}
                    className="border-b border-slate-100 px-4 py-3 text-slate-600"
                  >
                    {formatCell(row[column])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function QaResultPanel({ result }: { result: QaResult }) {
  return (
    <section className="mt-10 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div>
          <h2 className="text-2xl font-bold text-slate-900">QA 检测结果</h2>
          <p className="mt-2 text-sm text-slate-500">
            源文列：{result.columns.source ?? "未识别"}，译文列：
            {result.columns.target ?? "未识别"}，场景列：
            {result.columns.context ?? "未提供"}
          </p>
        </div>
        <span
          className={`rounded-full px-4 py-2 text-sm font-semibold ring-1 ${riskStyles[result.risk_level]}`}
        >
          风险等级：{result.risk_level}
        </span>
      </div>

      <div className="mt-6 grid gap-4 md:grid-cols-4 lg:grid-cols-7">
        <Metric label="问题总数" value={String(result.summary.total_issues)} />
        <Metric
          label="术语问题"
          value={String(result.summary.by_rule.terminology ?? 0)}
        />
        <Metric
          label="变量问题"
          value={String(result.summary.by_rule.variable ?? 0)}
        />
        <Metric
          label="一致性问题"
          value={String(result.summary.by_rule.consistency ?? 0)}
        />
        <Metric
          label="长度问题"
          value={String(result.summary.by_rule.ui_length ?? 0)}
        />
        <Metric
          label="重复问题"
          value={String(result.summary.by_rule.duplicate ?? 0)}
        />
        <Metric
          label="MT 痕迹"
          value={String(result.summary.by_rule.mt_trace ?? 0)}
        />
      </div>

      <div className="mt-6 rounded-xl bg-slate-50 p-4 ring-1 ring-slate-200">
        <p className="text-sm font-semibold text-slate-700">已启用规则</p>
        <p className="mt-2 text-sm text-slate-600">
          客户：{result.config.customer_id}
        </p>
        <p className="mt-1 text-sm text-slate-600">
          保护术语：{result.config.protected_terms.join(" / ")}
        </p>
        <p className="mt-1 text-sm text-slate-600">
          禁用术语：{result.config.forbidden_terms.join(" / ") || "无"}
        </p>
        <p className="mt-1 text-sm text-slate-600">
          必需术语：{result.config.required_terms.join(" / ") || "无"}
        </p>
        <p className="mt-1 text-sm text-slate-600">
          变量：{result.config.variables.join(" / ")}
        </p>
      </div>

      <div className="mt-6 overflow-x-auto">
        <h3 className="mb-3 text-lg font-semibold text-slate-900">
          结构化问题列表
        </h3>
        {result.issues.length === 0 ? (
          <p className="rounded-xl bg-emerald-50 p-4 text-sm text-emerald-700">
            未发现第一阶段 QA 风险。
          </p>
        ) : (
          <table className="min-w-full border-separate border-spacing-0 overflow-hidden rounded-xl bg-white text-sm ring-1 ring-slate-200">
            <thead className="bg-slate-100 text-left text-slate-700">
              <tr>
                <th className="border-b border-slate-200 px-4 py-3 font-semibold">
                  行号
                </th>
                <th className="border-b border-slate-200 px-4 py-3 font-semibold">
                  规则
                </th>
                <th className="border-b border-slate-200 px-4 py-3 font-semibold">
                  风险
                </th>
                <th className="border-b border-slate-200 px-4 py-3 font-semibold">
                  说明
                </th>
                <th className="border-b border-slate-200 px-4 py-3 font-semibold">
                  期望
                </th>
                <th className="border-b border-slate-200 px-4 py-3 font-semibold">
                  实际
                </th>
              </tr>
            </thead>
            <tbody>
              {result.issues.map((issue, index) => (
                <tr
                  key={`${issue.row_number}-${issue.rule_type}-${index}`}
                  className="odd:bg-white even:bg-slate-50"
                >
                  <td className="border-b border-slate-100 px-4 py-3 text-slate-600">
                    {issue.row_number}
                  </td>
                  <td className="border-b border-slate-100 px-4 py-3 text-slate-600">
                    {issue.rule_type}
                  </td>
                  <td className="border-b border-slate-100 px-4 py-3">
                    <span
                      className={`rounded-full px-2 py-1 text-xs font-semibold ring-1 ${riskStyles[issue.risk_level]}`}
                    >
                      {issue.risk_level}
                    </span>
                  </td>
                  <td className="min-w-72 border-b border-slate-100 px-4 py-3 text-slate-600">
                    {issue.message}
                  </td>
                  <td className="border-b border-slate-100 px-4 py-3 text-slate-600">
                    {issue.expected}
                  </td>
                  <td className="border-b border-slate-100 px-4 py-3 text-slate-600">
                    {issue.actual}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-white p-4 ring-1 ring-slate-200">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
        {label}
      </p>
      <p className="mt-2 break-words text-lg font-semibold text-slate-900">
        {value}
      </p>
    </div>
  );
}

function formatCell(value: string | number | boolean | null | undefined) {
  if (value === null || value === undefined || value === "") {
    return <span className="text-slate-400">—</span>;
  }

  return String(value);
}
