CREATE DATABASE superset;

\connect invoice_bi;

CREATE SCHEMA IF NOT EXISTS invoice;

CREATE TABLE IF NOT EXISTS invoice.import_batches (
    id UUID PRIMARY KEY,
    filename TEXT NOT NULL,
    source_encoding TEXT NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'imported',
    uploaded_by TEXT,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    notes TEXT
);

CREATE TABLE IF NOT EXISTS invoice.invoice_requests (
    id BIGSERIAL PRIMARY KEY,
    batch_id UUID NOT NULL REFERENCES invoice.import_batches(id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    raw_data JSONB NOT NULL,
    contract_company TEXT,
    project_name TEXT,
    worker_or_item TEXT,
    category TEXT,
    contract_start_date DATE,
    contract_end_date DATE,
    billing_department TEXT,
    billing_company TEXT,
    billing_company_code TEXT,
    billing_due_date DATE,
    payment_expected_date DATE,
    billing_target_amount NUMERIC(18, 2),
    billing_unit_amount NUMERIC(18, 2),
    billing_total_amount NUMERIC(18, 2),
    billing_total_amount_tax_included NUMERIC(18, 2),
    vendor_department TEXT,
    vendor_company TEXT,
    vendor_company_code TEXT,
    vendor_due_date DATE,
    vendor_payment_expected_date DATE,
    vendor_target_amount NUMERIC(18, 2),
    vendor_unit_amount NUMERIC(18, 2),
    vendor_total_amount NUMERIC(18, 2),
    vendor_total_amount_tax_included NUMERIC(18, 2),
    profit NUMERIC(18, 2),
    profit_rate NUMERIC(10, 4),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (batch_id, row_number)
);

CREATE INDEX IF NOT EXISTS idx_invoice_requests_batch_id ON invoice.invoice_requests(batch_id);
CREATE INDEX IF NOT EXISTS idx_invoice_requests_contract_company ON invoice.invoice_requests(contract_company);
CREATE INDEX IF NOT EXISTS idx_invoice_requests_billing_company ON invoice.invoice_requests(billing_company);
CREATE INDEX IF NOT EXISTS idx_invoice_requests_vendor_company ON invoice.invoice_requests(vendor_company);
CREATE INDEX IF NOT EXISTS idx_invoice_requests_payment_expected_date ON invoice.invoice_requests(payment_expected_date);
CREATE INDEX IF NOT EXISTS idx_invoice_requests_raw_data ON invoice.invoice_requests USING GIN (raw_data);

CREATE OR REPLACE VIEW invoice.v_invoice_monthly_summary AS
SELECT
    date_trunc('month', COALESCE(payment_expected_date, billing_due_date))::date AS invoice_month,
    contract_company,
    billing_company,
    vendor_company,
    category,
    COUNT(*) AS row_count,
    SUM(COALESCE(billing_target_amount, 0)) AS billing_target_amount,
    SUM(COALESCE(billing_total_amount, 0)) AS billing_total_amount,
    SUM(COALESCE(vendor_total_amount, 0)) AS vendor_total_amount,
    SUM(COALESCE(profit, COALESCE(billing_total_amount, 0) - COALESCE(vendor_total_amount, 0))) AS profit
FROM invoice.invoice_requests
GROUP BY 1, 2, 3, 4, 5;

CREATE OR REPLACE VIEW invoice.v_invoice_detail AS
SELECT
    r.id,
    b.filename,
    b.uploaded_at,
    r.row_number,
    r.contract_company,
    r.project_name,
    r.worker_or_item,
    r.category,
    r.contract_start_date,
    r.contract_end_date,
    r.billing_department,
    r.billing_company,
    r.billing_due_date,
    r.payment_expected_date,
    r.billing_target_amount,
    r.billing_total_amount,
    r.billing_total_amount_tax_included,
    r.vendor_department,
    r.vendor_company,
    r.vendor_payment_expected_date,
    r.vendor_total_amount,
    r.vendor_total_amount_tax_included,
    r.profit,
    r.profit_rate,
    r.raw_data
FROM invoice.invoice_requests r
JOIN invoice.import_batches b ON b.id = r.batch_id;
