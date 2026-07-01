import { NextRequest, NextResponse } from "next/server";
import { getPool } from "../../../lib/db";
import { fields } from "../../../lib/fields";
import { mapRecord, parseCsv } from "../../../lib/csv";

export const runtime = "nodejs";
export const maxDuration = 60;

export async function GET() {
  const { rows } = await getPool().query(
    `
    SELECT id, filename, source_encoding, row_count, uploaded_by, uploaded_at
    FROM invoice.import_batches
    ORDER BY uploaded_at DESC
    LIMIT 50
    `
  );
  return NextResponse.json({ imports: rows });
}

export async function POST(request: NextRequest) {
  const form = await request.formData();
  const file = form.get("file");
  const uploadedBy = String(form.get("uploaded_by") || "");

  if (!(file instanceof File)) {
    return NextResponse.json({ error: "CSV file is required." }, { status: 400 });
  }

  const buffer = Buffer.from(await file.arrayBuffer());
  const parsed = parseCsv(buffer);
  const mappedColumns = fields.map((field) => field.key);
  const insertColumns = ["batch_id", "row_number", "raw_data", ...mappedColumns];
  const placeholders = insertColumns.map((_, index) => `$${index + 1}`).join(", ");
  const insertSql = `
    INSERT INTO invoice.invoice_requests (${insertColumns.join(", ")})
    VALUES (${placeholders})
  `;

  const pool = getPool();
  const client = await pool.connect();
  try {
    await client.query("BEGIN");
    const batch = await client.query(
      `
      INSERT INTO invoice.import_batches (filename, source_encoding, row_count, uploaded_by)
      VALUES ($1, $2, $3, $4)
      RETURNING id, filename, source_encoding, row_count, uploaded_at
      `,
      [file.name || "upload.csv", parsed.encoding, parsed.records.length, uploadedBy || null]
    );

    const batchId = batch.rows[0].id;
    for (let index = 0; index < parsed.records.length; index += 1) {
      const record = parsed.records[index];
      const mapped = mapRecord(record);
      const values = [
        batchId,
        index + 1,
        JSON.stringify(record),
        ...mappedColumns.map((column) => mapped[column])
      ];
      await client.query(insertSql, values);
    }

    await client.query("COMMIT");
    return NextResponse.json({
      import: batch.rows[0],
      columns: parsed.columns,
      row_count: parsed.records.length
    });
  } catch (error) {
    await client.query("ROLLBACK");
    const message = error instanceof Error ? error.message : "Import failed.";
    return NextResponse.json({ error: message }, { status: 500 });
  } finally {
    client.release();
  }
}
