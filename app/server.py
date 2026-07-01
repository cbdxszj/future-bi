#!/usr/bin/env python3
import csv
import io
import json
import math
import os
import sqlite3
import sys
import uuid
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import cgi


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "invoice_analytics.db"
MAX_UPLOAD_BYTES = 80 * 1024 * 1024


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS imports (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                encoding TEXT NOT NULL,
                row_count INTEGER NOT NULL,
                columns_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS invoice_rows (
                import_id TEXT NOT NULL,
                row_number INTEGER NOT NULL,
                data_json TEXT NOT NULL,
                PRIMARY KEY (import_id, row_number),
                FOREIGN KEY (import_id) REFERENCES imports(id) ON DELETE CASCADE
            );
            """
        )


def decode_csv(raw):
    encodings = ("utf-8-sig", "cp932", "shift_jis", "utf-16", "gb18030")
    last_error = None
    for encoding in encodings:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"CSV encoding is not supported: {last_error}")


def normalize_headers(headers):
    seen = {}
    normalized = []
    for index, header in enumerate(headers):
        name = (header or "").strip() or f"Column {index + 1}"
        count = seen.get(name, 0)
        seen[name] = count + 1
        normalized.append(name if count == 0 else f"{name}_{count + 1}")
    return normalized


def parse_csv(raw):
    text, encoding = decode_csv(raw)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel

    reader = csv.reader(io.StringIO(text), dialect)
    rows = list(reader)
    if not rows:
        raise ValueError("CSV is empty.")

    columns = normalize_headers(rows[0])
    records = []
    for row_number, row in enumerate(rows[1:], start=1):
        if not any((cell or "").strip() for cell in row):
            continue
        padded = row + [""] * max(0, len(columns) - len(row))
        records.append({columns[i]: padded[i].strip() for i in range(len(columns))})
    return columns, records, encoding


def parse_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = (
        str(value)
        .strip()
        .replace(",", "")
        .replace("，", "")
        .replace("￥", "")
        .replace("¥", "")
        .replace("円", "")
        .replace(" ", "")
    )
    if cleaned in ("", "-", "－"):
        return None
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + cleaned[1:-1]
    try:
        number = float(cleaned)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def json_response(handler, payload, status=HTTPStatus.OK):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def error_response(handler, message, status=HTTPStatus.BAD_REQUEST):
    json_response(handler, {"error": message}, status)


def latest_import_id():
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM imports ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        return row["id"] if row else None


def get_import(import_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
    return dict(row) if row else None


def load_records(import_id):
    with connect() as conn:
        rows = conn.execute(
            "SELECT data_json FROM invoice_rows WHERE import_id = ? ORDER BY row_number",
            (import_id,),
        ).fetchall()
    return [json.loads(row["data_json"]) for row in rows]


class AppHandler(BaseHTTPRequestHandler):
    server_version = "InvoiceAnalytics/0.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self.serve_index()
            return
        if parsed.path == "/api/imports":
            self.handle_imports()
            return
        if parsed.path == "/api/columns":
            self.handle_columns(parsed.query)
            return
        if parsed.path == "/api/sample":
            self.handle_sample(parsed.query)
            return
        error_response(self, "Not found", HTTPStatus.NOT_FOUND)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/upload":
            self.handle_upload()
            return
        if parsed.path == "/api/analyze":
            self.handle_analyze()
            return
        error_response(self, "Not found", HTTPStatus.NOT_FOUND)

    def serve_index(self):
        body = INDEX_HTML.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_imports(self):
        with connect() as conn:
            rows = conn.execute(
                "SELECT id, filename, encoding, row_count, created_at FROM imports ORDER BY created_at DESC"
            ).fetchall()
        json_response(self, {"imports": [dict(row) for row in rows]})

    def handle_columns(self, query):
        params = parse_qs(query)
        import_id = params.get("import_id", [latest_import_id()])[0]
        if not import_id:
            json_response(self, {"columns": [], "numeric_columns": [], "import": None})
            return
        imp = get_import(import_id)
        if not imp:
            error_response(self, "Import not found", HTTPStatus.NOT_FOUND)
            return
        columns = json.loads(imp["columns_json"])
        records = load_records(import_id)[:300]
        numeric_columns = []
        for col in columns:
            values = [parse_number(record.get(col)) for record in records]
            valid = [value for value in values if value is not None]
            if valid and len(valid) >= max(1, min(5, len(records) // 10)):
                numeric_columns.append(col)
        json_response(
            self,
            {
                "import": {
                    "id": imp["id"],
                    "filename": imp["filename"],
                    "encoding": imp["encoding"],
                    "row_count": imp["row_count"],
                    "created_at": imp["created_at"],
                },
                "columns": columns,
                "numeric_columns": numeric_columns,
            },
        )

    def handle_sample(self, query):
        params = parse_qs(query)
        import_id = params.get("import_id", [latest_import_id()])[0]
        if not import_id:
            json_response(self, {"rows": []})
            return
        records = load_records(import_id)[:20]
        json_response(self, {"rows": records})

    def handle_upload(self):
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        if content_length <= 0 or content_length > MAX_UPLOAD_BYTES:
            error_response(self, "Upload is empty or too large.")
            return

        form = cgi.FieldStorage(
            fp=self.rfile,
            headers=self.headers,
            environ={
                "REQUEST_METHOD": "POST",
                "CONTENT_TYPE": self.headers.get("Content-Type"),
                "CONTENT_LENGTH": str(content_length),
            },
        )
        file_item = form["file"] if "file" in form else None
        if file_item is None or not getattr(file_item, "file", None):
            error_response(self, "Please choose a CSV file.")
            return

        raw = file_item.file.read()
        filename = Path(file_item.filename or "upload.csv").name
        try:
            columns, records, encoding = parse_csv(raw)
        except Exception as exc:
            error_response(self, str(exc))
            return

        import_id = uuid.uuid4().hex
        created_at = datetime.now().isoformat(timespec="seconds")
        with connect() as conn:
            conn.execute(
                """
                INSERT INTO imports (id, filename, encoding, row_count, columns_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (import_id, filename, encoding, len(records), json.dumps(columns, ensure_ascii=False), created_at),
            )
            conn.executemany(
                "INSERT INTO invoice_rows (import_id, row_number, data_json) VALUES (?, ?, ?)",
                (
                    (import_id, index, json.dumps(record, ensure_ascii=False))
                    for index, record in enumerate(records, start=1)
                ),
            )

        json_response(
            self,
            {
                "import_id": import_id,
                "filename": filename,
                "encoding": encoding,
                "row_count": len(records),
                "columns": columns,
            },
        )

    def handle_analyze(self):
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        payload = json.loads(self.rfile.read(content_length).decode("utf-8") or "{}")
        import_id = payload.get("import_id") or latest_import_id()
        dimension = payload.get("dimension")
        metric = payload.get("metric")
        aggregation = payload.get("aggregation", "sum")
        limit = int(payload.get("limit") or 20)

        if not import_id or not dimension:
            error_response(self, "Please select an import and dimension.")
            return

        records = load_records(import_id)
        groups = {}
        for record in records:
            key = record.get(dimension) or "(blank)"
            bucket = groups.setdefault(key, {"count": 0, "sum": 0.0, "values": []})
            bucket["count"] += 1
            if metric:
                value = parse_number(record.get(metric))
                if value is not None:
                    bucket["sum"] += value
                    bucket["values"].append(value)

        data = []
        for key, bucket in groups.items():
            if aggregation == "count" or not metric:
                value = bucket["count"]
            elif aggregation == "avg":
                value = bucket["sum"] / len(bucket["values"]) if bucket["values"] else 0
            elif aggregation == "max":
                value = max(bucket["values"]) if bucket["values"] else 0
            elif aggregation == "min":
                value = min(bucket["values"]) if bucket["values"] else 0
            else:
                value = bucket["sum"]
            data.append({"label": key, "value": round(value, 2), "count": bucket["count"]})

        data.sort(key=lambda item: item["value"], reverse=True)
        json_response(
            self,
            {
                "dimension": dimension,
                "metric": metric,
                "aggregation": aggregation,
                "rows": data[: max(1, min(limit, 100))],
                "total_groups": len(data),
            },
        )


INDEX_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>请求书数据分析平台</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --text: #1f2937;
      --muted: #687385;
      --line: #d9dee7;
      --accent: #0f766e;
      --accent-dark: #115e59;
      --blue: #2563eb;
      --amber: #c2410c;
      --shadow: 0 10px 30px rgba(24, 39, 75, 0.08);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--text);
    }
    header {
      background: #111827;
      color: white;
      padding: 18px 28px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }
    h1 { margin: 0; font-size: 20px; font-weight: 700; letter-spacing: 0; }
    main { padding: 24px; max-width: 1440px; margin: 0 auto; }
    .grid {
      display: grid;
      grid-template-columns: 340px minmax(0, 1fr);
      gap: 20px;
      align-items: start;
    }
    .panel {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      box-shadow: var(--shadow);
    }
    .panel h2 {
      font-size: 15px;
      margin: 0;
      padding: 16px 16px 0;
    }
    .section { padding: 16px; border-top: 1px solid var(--line); }
    .section:first-of-type { border-top: 0; }
    label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 6px; }
    select, input[type="number"], input[type="file"] {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: white;
      color: var(--text);
      padding: 9px 10px;
      font-size: 14px;
      min-height: 38px;
    }
    button {
      border: 0;
      border-radius: 6px;
      padding: 10px 12px;
      background: var(--accent);
      color: white;
      font-weight: 650;
      cursor: pointer;
      min-height: 38px;
    }
    button:hover { background: var(--accent-dark); }
    button.secondary { background: #e5e7eb; color: #111827; }
    button.secondary:hover { background: #d1d5db; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .stack { display: grid; gap: 12px; }
    .status {
      font-size: 13px;
      color: var(--muted);
      line-height: 1.45;
      min-height: 20px;
    }
    .meta {
      display: grid;
      grid-template-columns: repeat(4, minmax(110px, 1fr));
      gap: 10px;
      padding: 16px;
    }
    .stat {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #fbfcfe;
      min-width: 0;
    }
    .stat span { display: block; color: var(--muted); font-size: 12px; margin-bottom: 4px; }
    .stat strong { font-size: 16px; overflow-wrap: anywhere; }
    .tabs {
      display: flex;
      gap: 8px;
      padding: 0 16px 16px;
      border-bottom: 1px solid var(--line);
    }
    .tab {
      background: #eef2f7;
      color: #1f2937;
      padding: 8px 12px;
    }
    .tab.active { background: var(--blue); color: white; }
    .chart-tools {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 14px 16px;
      border-bottom: 1px solid var(--line);
    }
    canvas {
      width: 100%;
      height: 520px;
      display: block;
      background: white;
      border-radius: 0 0 8px 8px;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
      background: white;
    }
    th, td {
      border-bottom: 1px solid var(--line);
      padding: 9px 10px;
      text-align: left;
      max-width: 260px;
      overflow-wrap: anywhere;
    }
    th { background: #f3f4f6; font-size: 12px; color: #4b5563; position: sticky; top: 0; }
    .table-wrap { overflow: auto; max-height: 520px; }
    .hidden { display: none; }
    @media (max-width: 900px) {
      main { padding: 14px; }
      .grid { grid-template-columns: 1fr; }
      .meta { grid-template-columns: 1fr 1fr; }
      canvas { height: 420px; }
    }
  </style>
</head>
<body>
  <header>
    <h1>请求书数据分析平台</h1>
    <div id="headerStatus" class="status">上传 CSV 后选择维度和图表</div>
  </header>
  <main>
    <div class="grid">
      <aside class="panel">
        <h2>数据导入</h2>
        <div class="section stack">
          <input id="fileInput" type="file" accept=".csv,text/csv">
          <button id="uploadBtn">上传并入库</button>
          <div id="uploadStatus" class="status"></div>
        </div>
        <div class="section stack">
          <div>
            <label for="importSelect">数据批次</label>
            <select id="importSelect"></select>
          </div>
          <button class="secondary" id="refreshBtn">刷新批次</button>
        </div>
        <h2>分析设置</h2>
        <div class="section stack">
          <div>
            <label for="dimensionSelect">维度</label>
            <select id="dimensionSelect"></select>
          </div>
          <div>
            <label for="metricSelect">指标</label>
            <select id="metricSelect"></select>
          </div>
          <div class="row">
            <div>
              <label for="aggregationSelect">聚合</label>
              <select id="aggregationSelect">
                <option value="sum">合计</option>
                <option value="count">件数</option>
                <option value="avg">平均</option>
                <option value="max">最大</option>
                <option value="min">最小</option>
              </select>
            </div>
            <div>
              <label for="limitInput">显示 Top N</label>
              <input id="limitInput" type="number" min="1" max="100" value="20">
            </div>
          </div>
          <div>
            <label for="chartTypeSelect">图表</label>
            <select id="chartTypeSelect">
              <option value="bar">柱状图</option>
              <option value="line">折线图</option>
              <option value="pie">饼图</option>
            </select>
          </div>
          <button id="analyzeBtn">生成结果图</button>
        </div>
      </aside>

      <section class="panel">
        <div class="meta">
          <div class="stat"><span>文件</span><strong id="metaFile">-</strong></div>
          <div class="stat"><span>记录数</span><strong id="metaRows">-</strong></div>
          <div class="stat"><span>编码</span><strong id="metaEncoding">-</strong></div>
          <div class="stat"><span>字段数</span><strong id="metaColumns">-</strong></div>
        </div>
        <div class="tabs">
          <button class="tab active" data-view="chart">图表</button>
          <button class="tab" data-view="table">明细预览</button>
        </div>
        <div id="chartView">
          <div class="chart-tools">
            <div id="chartTitle" class="status">等待生成图表</div>
            <button class="secondary" id="downloadBtn">下载 PNG</button>
          </div>
          <canvas id="chartCanvas" width="1200" height="620"></canvas>
        </div>
        <div id="tableView" class="table-wrap hidden">
          <table id="sampleTable"></table>
        </div>
      </section>
    </div>
  </main>

  <script>
    const state = { columns: [], numericColumns: [], result: null, chartType: "bar" };
    const $ = (id) => document.getElementById(id);

    async function api(path, options = {}) {
      const response = await fetch(path, options);
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || "请求失败");
      return payload;
    }

    function setStatus(text) {
      $("headerStatus").textContent = text;
    }

    function fillSelect(select, values, includeBlank = false) {
      select.innerHTML = "";
      if (includeBlank) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "无";
        select.appendChild(option);
      }
      values.forEach((value) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = value;
        select.appendChild(option);
      });
    }

    async function loadImports(selectedId = "") {
      const payload = await api("/api/imports");
      const select = $("importSelect");
      select.innerHTML = "";
      payload.imports.forEach((item) => {
        const option = document.createElement("option");
        option.value = item.id;
        option.textContent = `${item.filename} · ${item.row_count}行 · ${item.created_at}`;
        select.appendChild(option);
      });
      if (selectedId) select.value = selectedId;
      if (select.value) await loadColumns(select.value);
      else setStatus("还没有导入数据");
    }

    async function loadColumns(importId) {
      const payload = await api(`/api/columns?import_id=${encodeURIComponent(importId)}`);
      state.columns = payload.columns;
      state.numericColumns = payload.numeric_columns;
      fillSelect($("dimensionSelect"), payload.columns);
      fillSelect($("metricSelect"), payload.numeric_columns, true);
      if (payload.numeric_columns.length) $("metricSelect").value = payload.numeric_columns[0];
      const imp = payload.import;
      $("metaFile").textContent = imp ? imp.filename : "-";
      $("metaRows").textContent = imp ? imp.row_count.toLocaleString() : "-";
      $("metaEncoding").textContent = imp ? imp.encoding : "-";
      $("metaColumns").textContent = payload.columns.length.toLocaleString();
      setStatus(imp ? `当前数据：${imp.filename}` : "请选择数据批次");
      await loadSample(importId);
    }

    async function loadSample(importId) {
      const payload = await api(`/api/sample?import_id=${encodeURIComponent(importId)}`);
      renderTable(payload.rows);
    }

    function renderTable(rows) {
      const table = $("sampleTable");
      if (!rows.length) {
        table.innerHTML = "<tbody><tr><td>暂无数据</td></tr></tbody>";
        return;
      }
      const columns = Object.keys(rows[0]);
      table.innerHTML = `<thead><tr>${columns.map((col) => `<th>${escapeHtml(col)}</th>`).join("")}</tr></thead>` +
        `<tbody>${rows.map((row) => `<tr>${columns.map((col) => `<td>${escapeHtml(row[col] || "")}</td>`).join("")}</tr>`).join("")}</tbody>`;
    }

    function escapeHtml(value) {
      return String(value).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[ch]));
    }

    async function uploadFile() {
      const file = $("fileInput").files[0];
      if (!file) {
        $("uploadStatus").textContent = "请选择 CSV 文件";
        return;
      }
      const form = new FormData();
      form.append("file", file);
      $("uploadStatus").textContent = "上传和入库中...";
      const payload = await api("/api/upload", { method: "POST", body: form });
      $("uploadStatus").textContent = `已导入 ${payload.row_count.toLocaleString()} 行，编码 ${payload.encoding}`;
      await loadImports(payload.import_id);
    }

    async function analyze() {
      const payload = await api("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          import_id: $("importSelect").value,
          dimension: $("dimensionSelect").value,
          metric: $("metricSelect").value,
          aggregation: $("aggregationSelect").value,
          limit: $("limitInput").value
        })
      });
      state.result = payload;
      state.chartType = $("chartTypeSelect").value;
      $("chartTitle").textContent = `${payload.dimension} / ${payload.aggregation}${payload.metric ? " / " + payload.metric : ""}`;
      drawChart();
    }

    function drawChart() {
      const canvas = $("chartCanvas");
      const ctx = canvas.getContext("2d");
      const rows = state.result ? state.result.rows : [];
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      if (!rows.length) {
        ctx.fillStyle = "#687385";
        ctx.font = "24px sans-serif";
        ctx.fillText("暂无图表数据", 48, 80);
        return;
      }
      if (state.chartType === "pie") drawPie(ctx, rows, canvas);
      else if (state.chartType === "line") drawLine(ctx, rows, canvas);
      else drawBar(ctx, rows, canvas);
    }

    function niceNumber(value) {
      return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });
    }

    function label(text, max = 18) {
      const str = String(text);
      return str.length > max ? str.slice(0, max - 1) + "…" : str;
    }

    function drawAxes(ctx, canvas, max) {
      const left = 80, top = 44, right = 38, bottom = 120;
      ctx.strokeStyle = "#d9dee7";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(left, top);
      ctx.lineTo(left, canvas.height - bottom);
      ctx.lineTo(canvas.width - right, canvas.height - bottom);
      ctx.stroke();
      ctx.fillStyle = "#687385";
      ctx.font = "13px sans-serif";
      for (let i = 0; i <= 4; i++) {
        const y = top + (canvas.height - top - bottom) * i / 4;
        const value = max * (1 - i / 4);
        ctx.fillText(niceNumber(value), 12, y + 4);
        ctx.strokeStyle = "#eef2f7";
        ctx.beginPath();
        ctx.moveTo(left, y);
        ctx.lineTo(canvas.width - right, y);
        ctx.stroke();
      }
      return { left, top, right, bottom, width: canvas.width - left - right, height: canvas.height - top - bottom };
    }

    function drawBar(ctx, rows, canvas) {
      const max = Math.max(...rows.map((row) => row.value), 1);
      const box = drawAxes(ctx, canvas, max);
      const gap = 8;
      const barWidth = Math.max(8, (box.width - gap * (rows.length - 1)) / rows.length);
      rows.forEach((row, i) => {
        const h = box.height * row.value / max;
        const x = box.left + i * (barWidth + gap);
        const y = box.top + box.height - h;
        ctx.fillStyle = i % 2 ? "#2563eb" : "#0f766e";
        ctx.fillRect(x, y, barWidth, h);
        ctx.save();
        ctx.translate(x + barWidth / 2, canvas.height - box.bottom + 16);
        ctx.rotate(-Math.PI / 4);
        ctx.fillStyle = "#4b5563";
        ctx.font = "12px sans-serif";
        ctx.fillText(label(row.label, 20), 0, 0);
        ctx.restore();
      });
    }

    function drawLine(ctx, rows, canvas) {
      const max = Math.max(...rows.map((row) => row.value), 1);
      const box = drawAxes(ctx, canvas, max);
      const step = rows.length > 1 ? box.width / (rows.length - 1) : box.width;
      ctx.strokeStyle = "#c2410c";
      ctx.lineWidth = 3;
      ctx.beginPath();
      rows.forEach((row, i) => {
        const x = box.left + i * step;
        const y = box.top + box.height - box.height * row.value / max;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      rows.forEach((row, i) => {
        const x = box.left + i * step;
        const y = box.top + box.height - box.height * row.value / max;
        ctx.fillStyle = "#c2410c";
        ctx.beginPath();
        ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fill();
      });
    }

    function drawPie(ctx, rows, canvas) {
      const total = rows.reduce((sum, row) => sum + row.value, 0) || 1;
      const cx = 410, cy = 310, radius = 210;
      const colors = ["#0f766e", "#2563eb", "#c2410c", "#7c3aed", "#0891b2", "#be123c", "#4d7c0f", "#a16207"];
      let start = -Math.PI / 2;
      rows.forEach((row, i) => {
        const angle = Math.PI * 2 * row.value / total;
        ctx.fillStyle = colors[i % colors.length];
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.arc(cx, cy, radius, start, start + angle);
        ctx.closePath();
        ctx.fill();
        start += angle;
      });
      ctx.font = "15px sans-serif";
      rows.slice(0, 16).forEach((row, i) => {
        const x = 700;
        const y = 80 + i * 30;
        ctx.fillStyle = colors[i % colors.length];
        ctx.fillRect(x, y - 12, 16, 16);
        ctx.fillStyle = "#1f2937";
        ctx.fillText(`${label(row.label, 24)} (${niceNumber(row.value)})`, x + 24, y + 1);
      });
    }

    function downloadPng() {
      const link = document.createElement("a");
      link.download = "invoice-analysis.png";
      link.href = $("chartCanvas").toDataURL("image/png");
      link.click();
    }

    document.querySelectorAll(".tab").forEach((button) => {
      button.addEventListener("click", () => {
        document.querySelectorAll(".tab").forEach((tab) => tab.classList.remove("active"));
        button.classList.add("active");
        $("chartView").classList.toggle("hidden", button.dataset.view !== "chart");
        $("tableView").classList.toggle("hidden", button.dataset.view !== "table");
      });
    });
    $("uploadBtn").addEventListener("click", () => uploadFile().catch((err) => $("uploadStatus").textContent = err.message));
    $("refreshBtn").addEventListener("click", () => loadImports().catch((err) => setStatus(err.message)));
    $("importSelect").addEventListener("change", (event) => loadColumns(event.target.value).catch((err) => setStatus(err.message)));
    $("analyzeBtn").addEventListener("click", () => analyze().catch((err) => setStatus(err.message)));
    $("chartTypeSelect").addEventListener("change", (event) => { state.chartType = event.target.value; drawChart(); });
    $("downloadBtn").addEventListener("click", downloadPng);
    loadImports().catch((err) => setStatus(err.message));
  </script>
</body>
</html>
"""


def main():
    init_db()
    port = int(os.environ.get("PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), AppHandler)
    print(f"Invoice analytics platform running at http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
