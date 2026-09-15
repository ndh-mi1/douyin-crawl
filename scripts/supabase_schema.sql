-- ==============================================================================
-- SUPABASE POSTGRESQL SCHEMA MIGRATION FOR DOUYIN-VI INDUSTRIAL PIPELINE
-- ==============================================================================
-- Run this script directly in the Supabase SQL Editor to initialize the database.

-- 1. ACCOUNTS TABLE
CREATE TABLE IF NOT EXISTS public.accounts (
    account_id TEXT PRIMARY KEY,
    token TEXT UNIQUE NOT NULL,
    email TEXT UNIQUE,
    password_hash TEXT,
    free_remaining INTEGER NOT NULL DEFAULT 1,
    credits INTEGER NOT NULL DEFAULT 0,
    free_used BOOLEAN NOT NULL DEFAULT FALSE,
    processed_jobs TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Index on token and email for high-speed authentication lookup
CREATE INDEX IF NOT EXISTS idx_accounts_token ON public.accounts (token);
CREATE INDEX IF NOT EXISTS idx_accounts_email ON public.accounts (lower(email));

-- 2. PAYOS ORDERS TABLE
CREATE TABLE IF NOT EXISTS public.payos_orders (
    order_code BIGINT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES public.accounts(account_id) ON DELETE CASCADE,
    package_id TEXT NOT NULL,
    amount INTEGER NOT NULL,
    credits INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    payment_link_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    paid_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_payos_orders_account ON public.payos_orders (account_id);
CREATE INDEX IF NOT EXISTS idx_payos_orders_status ON public.payos_orders (status);

-- 3. JOBS TRACKING TABLE (Cloud Jobs Worker)
CREATE TABLE IF NOT EXISTS public.jobs (
    job_id TEXT PRIMARY KEY,
    account_id TEXT REFERENCES public.accounts(account_id) ON DELETE SET NULL,
    video_url TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    step TEXT NOT NULL DEFAULT 'queued',
    progress INTEGER NOT NULL DEFAULT 0,
    message TEXT NOT NULL DEFAULT '',
    error TEXT,
    result_video_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_jobs_account ON public.jobs (account_id);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON public.jobs (status);

-- 4. ROW LEVEL SECURITY (RLS)
ALTER TABLE public.accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payos_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.jobs ENABLE ROW LEVEL SECURITY;

-- Allow backend service_role key full CRUD access
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE tablename = 'accounts' AND policyname = 'Service role has full access to accounts'
    ) THEN
        CREATE POLICY "Service role has full access to accounts" ON public.accounts
            FOR ALL USING (auth.role() = 'service_role');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE tablename = 'payos_orders' AND policyname = 'Service role has full access to payos_orders'
    ) THEN
        CREATE POLICY "Service role has full access to payos_orders" ON public.payos_orders
            FOR ALL USING (auth.role() = 'service_role');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE tablename = 'jobs' AND policyname = 'Service role has full access to jobs'
    ) THEN
        CREATE POLICY "Service role has full access to jobs" ON public.jobs
            FOR ALL USING (auth.role() = 'service_role');
    END IF;
END $$;

-- 5. HELPER FUNCTION FOR ATOMIC CREDIT DEDUCTION
CREATE OR REPLACE FUNCTION public.consume_credit_atomic(
    target_token_or_id TEXT,
    job_uuid TEXT
)
RETURNS TABLE (
    success BOOLEAN,
    reason TEXT,
    free_remaining INTEGER,
    credits INTEGER
) AS $$
DECLARE
    acc RECORD;
    deducted_source TEXT;
BEGIN
    SELECT * INTO acc FROM public.accounts 
    WHERE account_id = target_token_or_id OR token = target_token_or_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'Tài khoản không tồn tại'::TEXT, 0, 0;
        RETURN;
    END IF;

    -- Idempotent check
    IF job_uuid = ANY(acc.processed_jobs) THEN
        RETURN QUERY SELECT TRUE, 'Đã trừ credit trước đó (idempotent)'::TEXT, acc.free_remaining, acc.credits;
        RETURN;
    END IF;

    IF acc.free_remaining > 0 THEN
        UPDATE public.accounts
        SET free_remaining = acc.free_remaining - 1,
            free_used = TRUE,
            processed_jobs = array_append(acc.processed_jobs, job_uuid),
            updated_at = now()
        WHERE account_id = acc.account_id;
        deducted_source := 'lượt miễn phí';
        RETURN QUERY SELECT TRUE, ('Trừ 1 credit thành công (' || deducted_source || ')')::TEXT, acc.free_remaining - 1, acc.credits;
    ELSIF acc.credits > 0 THEN
        UPDATE public.accounts
        SET credits = acc.credits - 1,
            processed_jobs = array_append(acc.processed_jobs, job_uuid),
            updated_at = now()
        WHERE account_id = acc.account_id;
        deducted_source := 'credit PayOS';
        RETURN QUERY SELECT TRUE, ('Trừ 1 credit thành công (' || deducted_source || ')')::TEXT, acc.free_remaining, acc.credits - 1;
    ELSE
        RETURN QUERY SELECT FALSE, 'Tài khoản không đủ credit'::TEXT, acc.free_remaining, acc.credits;
    END IF;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
