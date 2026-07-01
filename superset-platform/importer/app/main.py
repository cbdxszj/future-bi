import csv
import io
import math
import os
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psycopg
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://invoice_bi:invoice_bi_password@localhost:5432/invoice_bi",
)
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", "./uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Invoice CSV Importer", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FIELD_MAP = {
    "契約先名": "contract_company",
    "案件名": "project_name",
    "作業者／品名": "worker_or_item",
    "カテゴリ": "category",
    "契約開始日": "contract_start_date",
    "契約終了日": "contract_end_date",
    "請求先担当部署": "billing_department",
    "請求先": "billing_company",
    "請求先コード": "billing_company_code",
    "請求締日": "billing_due_date",
    "入金予定日": "payment_expected_date",
    "請求対象金額": "billing_target_amount",
    "単価請求額": "billing_unit_amount",
    "請求合計額": "billing_total_amount",
    "請求税込合計額": "billing_total_amount_tax_included",
    "支払先担当部署": "vendor_department",
    "支払先": "vendor_company",
    "支払先コード": "vendor_company_code",
    "支払締日": "vendor_due_date",
    "支払予定日": "vendor_payment_expected_date",
    "支払対象金額": "vendor_target_amount",
    "単価支払額": "vendor_unit_amount",
    "支払合計額": "vendor_total_amount",
    "支払税込合計額": "vendor_total_amount_tax_included",
    "利益": "profit",
    "利益率": "profit_rate",
}

DATE_COLUMNS = {
    "contract_start_date",
    "contract_end_date",
    "billing_due_date",
    "payment_expected_date",
    "vendor_due_date",
    "vendor_payment_expected_date",
}

NUMBER_COLUMNS = {
    "billing_target_amount",
    "billing_unit_amount",
    "billing_total_amount",
    "billing_total_amount_tax_included",
    "vendor_target_amount",
    "vendor_unit_amount",
    "vendor_total_amount",
    "vendor_total_amount_tax_included",
    "profit",
    "profit_rate",
}


def decode_csv(raw: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "cp932", "shift_jis", "utf-16", "gb18030"):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise HTTPException(status_code=400, detail="CSV encoding is not supported.")


def normalize_headers(headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    result = []
    for index, header in enumerate(headers):
        name = (header or "").strip() or f"Column {index + 1}"
        count = seen.get(name, 0)
        seen[name] = count + 1
        result.append(name if count == 0 else f"{name}_{count + 1}")
    return result


def parse_csv(raw: bytes) -> tuple[list[str], list[dict[str, str]], str]:
    text, encoding = decode_csv(raw)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel

    reader = csv.reader(io.StringIO(text), dialect)
    rows = list(reader)
    if not rows:
        raise HTTPException(status_code=400, detail="CSV is empty.")

    columns = normalize_headers(rows[0])
    records = []
    for row_number, row in enumerate(rows[1:], start=1):
        if not any((cell or "").strip() for cell in row):
            continue
        padded = row + [""] * max(0, len(columns) - len(row))
        records.append(
            {columns[i]: (padded[i] or "").strip() for i in range(len(columns))}
        )
    return columns, records, encoding


def parse_number(value: Any) -> float | None:
    if value is None:
        return None
    cleaned = (
        str(value)
        .strip()
        .replace(",", "")
        .replace("，", "")
        .replace("￥", "")
        .replace("¥", "")
        .replace("円", "")
        .replace("%", "")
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


def parse_date(value: Any) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    text = re.sub(r"[.年]", "/", text)
    text = text.replace("月", "/").replace("日", "")
    for fmt in ("%Y/%m/%d", "%Y-%m-%d", "%Y/%m"):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.date()
        except ValueError:
            continue
    return None


def typed_value(column: str, value: Any) -> Any:
    if column in DATE_COLUMNS:
        return parse_date(value)
    if column in NUMBER_COLUMNS:
        return parse_number(value)
    return value or None


def mapped_row(record: dict[str, str]) -> dict[str, Any]:
    mapped = {target: None for target in FIELD_MAP.values()}
    for source, target in FIELD_MAP.items():
        if source in record:
            mapped[target] = typed_value(target, record.get(source))
    return mapped


def db():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """
    <!doctype html>
    <html lang="zh-CN">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>请求书 CSV 导入</title>
      <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 0; background: #f6f7f9; color: #1f2937; }
        main { max-width: 880px; margin: 40px auto; background: white; border: 1px solid #d9dee7; border-radius: 8px; padding: 24px; }
        h1 { font-size: 22px; margin: 0 0 20px; }
        form { display: grid; gap: 14px; }
        input, button { font-size: 15px; padding: 10px; border-radius: 6px; border: 1px solid #d9dee7; }
        button { background: #0f766e; color: white; border: 0; font-weight: 700; cursor: pointer; }
        pre { background: #111827; color: white; padding: 16px; border-radius: 8px; overflow: auto; min-height: 120px; }
      </style>
    </head>
    <body>
      <main>
        <h1>请求书 CSV 导入</h1>
        <form id="form">
          <input name="file" type="file" accept=".csv,text/csv" required>
          <input name="uploaded_by" placeholder="导入人，可选">
          <button>上传并写入 PostgreSQL</button>
        </form>
        <pre id="result">等待上传</pre>
      </main>
      <script>
        document.querySelector("#form").addEventListener("submit", async (event) => {
          event.preventDefault();
          const result = document.querySelector("#result");
          result.textContent = "导入中...";
          const form = new FormData(event.target);
          const response = await fetch("/imports", { method: "POST", body: form });
          const payload = await response.json();
          result.textContent = JSON.stringify(payload, null, 2);
        });
      </script>
    </body>
    </html>
    """


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/imports")
def list_imports() -> dict[str, Any]:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT id, filename, source_encoding, row_count, status, uploaded_by, uploaded_at
            FROM invoice.import_batches
            ORDER BY uploaded_at DESC
            LIMIT 50
            """
        ).fetchall()
    return {"imports": rows}


@app.post("/imports")
async def create_import(
    file: UploadFile = File(...),
    uploaded_by: str | None = Form(default=None),
) -> dict[str, Any]:
    raw = await file.read()
    columns, records, encoding = parse_csv(raw)
    batch_id = uuid.uuid4()
    filename = Path(file.filename or "upload.csv").name
    stored_path = UPLOAD_DIR / f"{batch_id}_{filename}"
    stored_path.write_bytes(raw)

    insert_columns = [
        "batch_id",
        "row_number",
        "raw_data",
        *FIELD_MAP.values(),
    ]
    placeholders = ", ".join(["%s"] * len(insert_columns))
    sql = f"""
        INSERT INTO invoice.invoice_requests ({", ".join(insert_columns)})
        VALUES ({placeholders})
    """

    with db() as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO invoice.import_batches
                (id, filename, source_encoding, row_count, uploaded_by)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (batch_id, filename, encoding, len(records), uploaded_by),
            )
            for row_number, record in enumerate(records, start=1):
                mapped = mapped_row(record)
                values = [
                    batch_id,
                    row_number,
                    Jsonb(record),
                    *[mapped[column] for column in FIELD_MAP.values()],
                ]
                conn.execute(sql, values)

    return {
        "batch_id": str(batch_id),
        "filename": filename,
        "encoding": encoding,
        "row_count": len(records),
        "columns": columns,
        "stored_path": str(stored_path),
    }


@app.get("/stats")
def stats() -> dict[str, Any]:
    with db() as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS rows,
                COUNT(DISTINCT batch_id) AS batches,
                SUM(COALESCE(billing_total_amount, 0)) AS billing_total_amount,
                SUM(COALESCE(vendor_total_amount, 0)) AS vendor_total_amount,
                SUM(COALESCE(profit, COALESCE(billing_total_amount, 0) - COALESCE(vendor_total_amount, 0))) AS profit
            FROM invoice.invoice_requests
            """
        ).fetchone()
    return {"totals": totals}
