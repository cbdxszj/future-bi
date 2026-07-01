export type FieldDef = {
  key: string;
  label: string;
  source?: string;
  kind: "text" | "date" | "number";
};

export const fields: FieldDef[] = [
  { key: "contract_company", label: "契約先名", source: "契約先名", kind: "text" },
  { key: "project_name", label: "案件名", source: "案件名", kind: "text" },
  { key: "worker_or_item", label: "作業者／品名", source: "作業者／品名", kind: "text" },
  { key: "category", label: "カテゴリ", source: "カテゴリ", kind: "text" },
  { key: "contract_start_date", label: "契約開始日", source: "契約開始日", kind: "date" },
  { key: "contract_end_date", label: "契約終了日", source: "契約終了日", kind: "date" },
  { key: "billing_department", label: "請求先担当部署", source: "請求先担当部署", kind: "text" },
  { key: "billing_company", label: "請求先", source: "請求先", kind: "text" },
  { key: "billing_company_code", label: "請求先コード", source: "請求先コード", kind: "text" },
  { key: "billing_due_date", label: "請求締日", source: "請求締日", kind: "date" },
  { key: "payment_expected_date", label: "入金予定日", source: "入金予定日", kind: "date" },
  { key: "billing_target_amount", label: "請求対象金額", source: "請求対象金額", kind: "number" },
  { key: "billing_unit_amount", label: "単価請求額", source: "単価請求額", kind: "number" },
  { key: "billing_total_amount", label: "請求合計額", source: "請求合計額", kind: "number" },
  { key: "billing_total_amount_tax_included", label: "請求税込合計額", source: "請求税込合計額", kind: "number" },
  { key: "vendor_department", label: "支払先担当部署", source: "支払先担当部署", kind: "text" },
  { key: "vendor_company", label: "支払先", source: "支払先", kind: "text" },
  { key: "vendor_company_code", label: "支払先コード", source: "支払先コード", kind: "text" },
  { key: "vendor_due_date", label: "支払締日", source: "支払締日", kind: "date" },
  { key: "vendor_payment_expected_date", label: "支払予定日", source: "支払予定日", kind: "date" },
  { key: "vendor_target_amount", label: "支払対象金額", source: "支払対象金額", kind: "number" },
  { key: "vendor_unit_amount", label: "単価支払額", source: "単価支払額", kind: "number" },
  { key: "vendor_total_amount", label: "支払合計額", source: "支払合計額", kind: "number" },
  { key: "vendor_total_amount_tax_included", label: "支払税込合計額", source: "支払税込合計額", kind: "number" },
  { key: "profit", label: "利益", source: "利益", kind: "number" },
  { key: "profit_rate", label: "利益率", source: "利益率", kind: "number" }
];

export const dimensionFields = fields.filter((field) => field.kind !== "number");
export const metricFields = fields.filter((field) => field.kind === "number");
export const allowedFieldKeys = new Set(fields.map((field) => field.key));
