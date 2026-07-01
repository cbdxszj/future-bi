CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS invoice;

CREATE TABLE IF NOT EXISTS invoice.import_batches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename TEXT NOT NULL,
    source_encoding TEXT NOT NULL,
    row_count INTEGER NOT NULL DEFAULT 0,
    uploaded_by TEXT,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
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
