import { NextResponse } from "next/server";
import { dimensionFields, metricFields } from "../../../lib/fields";

export const runtime = "nodejs";

export function GET() {
  return NextResponse.json({
    dimensions: dimensionFields,
    metrics: metricFields,
    aggregations: [
      { key: "sum", label: "合计" },
      { key: "count", label: "件数" },
      { key: "avg", label: "平均" },
      { key: "max", label: "最大" },
      { key: "min", label: "最小" }
    ]
  });
}
