import { NextRequest, NextResponse } from "next/server";
import { getPool } from "../../../lib/db";
import { allowedFieldKeys, fields } from "../../../lib/fields";

export const runtime = "nodejs";
export const maxDuration = 60;

const aggregations = new Set(["sum", "count", "avg", "max", "min"]);

export async function POST(request: NextRequest) {
  const body = await request.json();
  const dimension = String(body.dimension || "contract_company");
  const metric = String(body.metric || "billing_target_amount");
  const aggregation = String(body.aggregation || "sum");
  const chartType = String(body.chartType || "bar");
  const limit = Math.max(1, Math.min(Number(body.limit || 20), 100));
  const batchId = body.batchId ? String(body.batchId) : "";

  if (!allowedFieldKeys.has(dimension)) {
    return NextResponse.json({ error: "Invalid dimension." }, { status: 400 });
  }
  if (aggregation !== "count" && !allowedFieldKeys.has(metric)) {
    return NextResponse.json({ error: "Invalid metric." }, { status: 400 });
  }
  if (!aggregations.has(aggregation)) {
    return NextResponse.json({ error: "Invalid aggregation." }, { status: 400 });
  }

  const dimensionSql = `"${dimension}"`;
  const metricSql = `"${metric}"`;
  const valueSql = aggregation === "count" ? "COUNT(*)" : `${aggregation.toUpperCase()}(COALESCE(${metricSql}, 0))`;
  const params: unknown[] = [];
  const where = batchId ? "WHERE batch_id = $1" : "";
  if (batchId) params.push(batchId);
  params.push(limit);

  const { rows } = await getPool().query(
    `
    SELECT
      COALESCE(${dimensionSql}::text, '(blank)') AS label,
      ${valueSql}::float AS value,
      COUNT(*)::int AS count
    FROM invoice.invoice_requests
    ${where}
    GROUP BY 1
    ORDER BY value DESC
    LIMIT $${params.length}
    `,
    params
  );

  return NextResponse.json({
    dimension,
    dimensionLabel: fields.find((field) => field.key === dimension)?.label ?? dimension,
    metric,
    metricLabel: fields.find((field) => field.key === metric)?.label ?? metric,
    aggregation,
    chartType,
    rows
  });
}
