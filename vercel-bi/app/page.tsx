"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

type Field = {
  key: string;
  label: string;
  kind: "text" | "date" | "number";
};

type ImportBatch = {
  id: string;
  filename: string;
  source_encoding: string;
  row_count: number;
  uploaded_by: string | null;
  uploaded_at: string;
};

type ChartRow = {
  label: string;
  value: number;
  count: number;
};

type AnalyzeResult = {
  dimensionLabel: string;
  metricLabel: string;
  aggregation: string;
  chartType: string;
  rows: ChartRow[];
};

const fmt = new Intl.NumberFormat("ja-JP", { maximumFractionDigits: 2 });

export default function Page() {
  const [dimensions, setDimensions] = useState<Field[]>([]);
  const [metrics, setMetrics] = useState<Field[]>([]);
  const [imports, setImports] = useState<ImportBatch[]>([]);
  const [batchId, setBatchId] = useState("");
  const [dimension, setDimension] = useState("contract_company");
  const [metric, setMetric] = useState("billing_target_amount");
  const [aggregation, setAggregation] = useState("sum");
  const [chartType, setChartType] = useState("bar");
  const [limit, setLimit] = useState(20);
  const [status, setStatus] = useState("连接数据库后即可上传请求书 CSV");
  const [result, setResult] = useState<AnalyzeResult | null>(null);

  useEffect(() => {
    Promise.all([fetch("/api/schema").then((res) => res.json()), fetch("/api/imports").then((res) => res.json())])
      .then(([schema, importPayload]) => {
        setDimensions(schema.dimensions);
        setMetrics(schema.metrics);
        setImports(importPayload.imports || []);
        if (importPayload.imports?.[0]) setBatchId(importPayload.imports[0].id);
      })
      .catch((error) => setStatus(error.message));
  }, []);

  const currentImport = useMemo(() => imports.find((item) => item.id === batchId), [imports, batchId]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatus("上传并导入中...");
    const form = new FormData(event.currentTarget);
    const response = await fetch("/api/imports", { method: "POST", body: form });
    const payload = await response.json();
    if (!response.ok) {
      setStatus(payload.error || "导入失败");
      return;
    }
    setStatus(`已导入 ${payload.row_count} 行，编码 ${payload.import.source_encoding}`);
    const importsPayload = await fetch("/api/imports").then((res) => res.json());
    setImports(importsPayload.imports || []);
    setBatchId(payload.import.id);
  }

  async function analyze() {
    setStatus("生成分析结果中...");
    const response = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ batchId, dimension, metric, aggregation, chartType, limit })
    });
    const payload = await response.json();
    if (!response.ok) {
      setStatus(payload.error || "分析失败");
      return;
    }
    setResult(payload);
    setStatus("分析完成");
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <h1>Future BI</h1>
          <p>请求书 CSV 上传、入库和轻量数据分析</p>
        </div>
        <strong>{status}</strong>
      </header>

      <section className="layout">
        <aside className="panel controls">
          <h2>数据导入</h2>
          <form onSubmit={upload} className="stack">
            <input name="file" type="file" accept=".csv,text/csv" required />
            <input name="uploaded_by" placeholder="导入人，可选" />
            <button>上传 CSV</button>
          </form>

          <h2>分析设置</h2>
          <div className="stack">
            <div>
              <label>数据批次</label>
              <select value={batchId} onChange={(event) => setBatchId(event.target.value)}>
                <option value="">全部批次</option>
                {imports.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.filename} · {item.row_count}行
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label>维度</label>
              <select value={dimension} onChange={(event) => setDimension(event.target.value)}>
                {dimensions.map((field) => (
                  <option key={field.key} value={field.key}>
                    {field.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label>指标</label>
              <select value={metric} onChange={(event) => setMetric(event.target.value)}>
                {metrics.map((field) => (
                  <option key={field.key} value={field.key}>
                    {field.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid2">
              <div>
                <label>聚合</label>
                <select value={aggregation} onChange={(event) => setAggregation(event.target.value)}>
                  <option value="sum">合计</option>
                  <option value="count">件数</option>
                  <option value="avg">平均</option>
                  <option value="max">最大</option>
                  <option value="min">最小</option>
                </select>
              </div>
              <div>
                <label>Top N</label>
                <input value={limit} min={1} max={100} type="number" onChange={(event) => setLimit(Number(event.target.value))} />
              </div>
            </div>
            <div>
              <label>图表</label>
              <select value={chartType} onChange={(event) => setChartType(event.target.value)}>
                <option value="bar">柱状图</option>
                <option value="line">折线图</option>
              </select>
            </div>
            <button type="button" onClick={analyze}>
              生成结果图
            </button>
          </div>
        </aside>

        <section className="panel dashboard">
          <div className="summary">
            <Stat label="当前批次" value={currentImport?.filename || "全部批次"} />
            <Stat label="记录数" value={currentImport ? fmt.format(currentImport.row_count) : fmt.format(imports.reduce((sum, item) => sum + item.row_count, 0))} />
            <Stat label="编码" value={currentImport?.source_encoding || "-"} />
          </div>
          <div className="chartHeader">
            <h2>{result ? `${result.dimensionLabel} / ${result.metricLabel}` : "等待生成图表"}</h2>
            <span>{result ? result.aggregation : ""}</span>
          </div>
          <Chart result={result} chartType={chartType} />
        </section>
      </section>
    </main>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="stat">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function Chart({ result, chartType }: { result: AnalyzeResult | null; chartType: string }) {
  const rows = result?.rows || [];
  const width = 980;
  const height = 520;
  const left = 76;
  const top = 36;
  const bottom = 116;
  const right = 28;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;
  const max = Math.max(...rows.map((row) => Number(row.value)), 1);

  if (!rows.length) {
    return <div className="empty">上传数据后选择维度和指标生成图表</div>;
  }

  const points = rows.map((row, index) => {
    const x = left + (rows.length === 1 ? chartWidth / 2 : (chartWidth * index) / (rows.length - 1));
    const y = top + chartHeight - (chartHeight * Number(row.value)) / max;
    return `${x},${y}`;
  });

  return (
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="analysis chart" className="chart">
      {[0, 1, 2, 3, 4].map((tick) => {
        const y = top + (chartHeight * tick) / 4;
        const value = max * (1 - tick / 4);
        return (
          <g key={tick}>
            <line x1={left} y1={y} x2={width - right} y2={y} stroke="#eef2f7" />
            <text x={12} y={y + 4} fontSize="12" fill="#667085">
              {fmt.format(value)}
            </text>
          </g>
        );
      })}
      <line x1={left} y1={top} x2={left} y2={height - bottom} stroke="#d9dee7" />
      <line x1={left} y1={height - bottom} x2={width - right} y2={height - bottom} stroke="#d9dee7" />

      {chartType === "line" ? (
        <>
          <polyline points={points.join(" ")} fill="none" stroke="#c2410c" strokeWidth="3" />
          {rows.map((row, index) => {
            const [x, y] = points[index].split(",").map(Number);
            return <circle key={row.label} cx={x} cy={y} r="4" fill="#c2410c" />;
          })}
        </>
      ) : (
        rows.map((row, index) => {
          const gap = 8;
          const barWidth = Math.max(10, (chartWidth - gap * (rows.length - 1)) / rows.length);
          const barHeight = (chartHeight * Number(row.value)) / max;
          const x = left + index * (barWidth + gap);
          const y = top + chartHeight - barHeight;
          return <rect key={row.label} x={x} y={y} width={barWidth} height={barHeight} rx="3" fill={index % 2 ? "#2563eb" : "#0f766e"} />;
        })
      )}

      {rows.map((row, index) => {
        const gap = 8;
        const barWidth = Math.max(10, (chartWidth - gap * (rows.length - 1)) / rows.length);
        const x = chartType === "line" ? left + (rows.length === 1 ? chartWidth / 2 : (chartWidth * index) / (rows.length - 1)) : left + index * (barWidth + gap) + barWidth / 2;
        return (
          <text key={`${row.label}-label`} x={x} y={height - bottom + 22} fontSize="12" fill="#4b5563" textAnchor="end" transform={`rotate(-35 ${x} ${height - bottom + 22})`}>
            {row.label.length > 16 ? `${row.label.slice(0, 15)}...` : row.label}
          </text>
        );
      })}
    </svg>
  );
}
