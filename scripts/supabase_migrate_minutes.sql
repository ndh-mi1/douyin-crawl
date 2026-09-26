-- Migration: credit = minutes (free 10; consume N minutes per job)
-- Run in Supabase SQL Editor after deploy.

ALTER TABLE public.accounts
    ALTER COLUMN free_remaining SET DEFAULT 10;

-- Bump legacy trial: still had exactly 1 free clip → 10 free minutes
UPDATE public.accounts
SET free_remaining = 10
WHERE free_remaining = 1 AND free_used = FALSE;

CREATE OR REPLACE FUNCTION public.consume_credit_atomic(
    target_token_or_id TEXT,
    job_uuid TEXT,
    p_minutes INTEGER DEFAULT 1
)
RETURNS TABLE (
    success BOOLEAN,
    reason TEXT,
    free_remaining INTEGER,
    credits INTEGER
) AS $$
DECLARE
    acc RECORD;
    need INTEGER;
    from_free INTEGER;
    from_paid INTEGER;
    msg TEXT;
BEGIN
    need := GREATEST(1, COALESCE(p_minutes, 1));

    SELECT * INTO acc FROM public.accounts
    WHERE account_id = target_token_or_id OR token = target_token_or_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'Tài khoản không tồn tại'::TEXT, 0, 0;
        RETURN;
    END IF;

    IF job_uuid = ANY(acc.processed_jobs) THEN
        RETURN QUERY SELECT TRUE, 'Đã trừ credit trước đó (idempotent)'::TEXT, acc.free_remaining, acc.credits;
        RETURN;
    END IF;

    IF (acc.free_remaining + acc.credits) < need THEN
        RETURN QUERY SELECT FALSE,
            ('Tài khoản không đủ phút (cần ' || need || ', còn ' || (acc.free_remaining + acc.credits) || ')')::TEXT,
            acc.free_remaining, acc.credits;
        RETURN;
    END IF;

    from_free := LEAST(acc.free_remaining, need);
    from_paid := need - from_free;

    UPDATE public.accounts
    SET free_remaining = acc.free_remaining - from_free,
        credits = acc.credits - from_paid,
        free_used = CASE WHEN from_free > 0 THEN TRUE ELSE free_used END,
        processed_jobs = array_append(acc.processed_jobs, job_uuid),
        updated_at = now()
    WHERE account_id = acc.account_id;

    msg := 'Trừ ' || need || ' phút thành công';
    RETURN QUERY SELECT TRUE, msg::TEXT,
        acc.free_remaining - from_free,
        acc.credits - from_paid;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;
