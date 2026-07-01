import { TextDecoder } from "node:util";
import { fields } from "./fields";

export type CsvParseResult = {
  columns: string[];
  records: Record<string, string>[];
  encoding: string;
};

const encodings = ["utf-8", "shift_jis", "gb18030", "utf-16le"];

export function decodeCsv(buffer: Buffer): { text: string; encoding: string } {
  for (const encoding of encodings) {
    try {
      const decoder = new TextDecoder(encoding, { fatal: true });
      const text = decoder.decode(buffer);
      if (text.includes(",")) return { text: stripBom(text), encoding };
    } catch {
      // Try next encoding.
    }
  }
  throw new Error("CSV encoding is not supported.");
}

export function parseCsv(buffer: Buffer): CsvParseResult {
  const { text, encoding } = decodeCsv(buffer);
  const rows = parseRows(text);
  if (rows.length === 0) throw new Error("CSV is empty.");
  const columns = normalizeHeaders(rows[0]);
  const records = rows.slice(1).flatMap((row) => {
    if (!row.some((cell) => cell.trim())) return [];
    const record: Record<string, string> = {};
    columns.forEach((column, index) => {
      record[column] = (row[index] ?? "").trim();
    });
    return [record];
  });
  return { columns, records, encoding };
}

function stripBom(text: string) {
  return text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
}

function normalizeHeaders(headers: string[]) {
  const seen = new Map<string, number>();
  return headers.map((header, index) => {
    const base = header.trim() || `Column ${index + 1}`;
    const count = seen.get(base) ?? 0;
    seen.set(base, count + 1);
    return count === 0 ? base : `${base}_${count + 1}`;
  });
}

function parseRows(text: string) {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let inQuotes = false;

  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    const next = text[i + 1];

    if (char === '"') {
      if (inQuotes && next === '"') {
        cell += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (char === "," && !inQuotes) {
      row.push(cell);
      cell = "";
    } else if ((char === "\n" || char === "\r") && !inQuotes) {
      if (char === "\r" && next === "\n") i += 1;
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += char;
    }
  }

  if (cell.length > 0 || row.length > 0) {
    row.push(cell);
    rows.push(row);
  }
  return rows;
}

export function mapRecord(record: Record<string, string>) {
  const mapped: Record<string, string | number | null> = {};
  for (const field of fields) {
    const value = field.source ? record[field.source] : undefined;
    if (field.kind === "number") mapped[field.key] = parseNumber(value);
    else if (field.kind === "date") mapped[field.key] = parseDate(value);
    else mapped[field.key] = value || null;
  }
  return mapped;
}

function parseNumber(value: unknown) {
  const cleaned = String(value ?? "")
    .trim()
    .replaceAll(",", "")
    .replaceAll("，", "")
    .replaceAll("￥", "")
    .replaceAll("¥", "")
    .replaceAll("円", "")
    .replaceAll("%", "")
    .replaceAll(" ", "");
  if (!cleaned || cleaned === "-" || cleaned === "－") return null;
  const normalized = cleaned.startsWith("(") && cleaned.endsWith(")") ? `-${cleaned.slice(1, -1)}` : cleaned;
  const parsed = Number(normalized);
  return Number.isFinite(parsed) ? parsed : null;
}

function parseDate(value: unknown) {
  const text = String(value ?? "").trim();
  if (!text) return null;
  const normalized = text.replace(/[.年]/g, "/").replace("月", "/").replace("日", "");
  const match = normalized.match(/^(\d{4})[/-](\d{1,2})(?:[/-](\d{1,2}))?$/);
  if (!match) return null;
  const [, year, month, day = "1"] = match;
  return `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
}
