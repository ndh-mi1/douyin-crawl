-- ==============================================================================
-- SUPABASE AUTH 2-WAY AUTO-SYNC TRIGGERS (SINGLE SOURCE OF TRUTH: auth.users)
-- ==============================================================================

CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER AS $$
DECLARE
    new_acc_id TEXT;
    new_token TEXT;
BEGIN
    IF NEW.email IS NOT NULL AND NOT EXISTS (SELECT 1 FROM public.accounts WHERE email = lower(NEW.email)) THEN
        new_acc_id := 'acc_' || substring(replace(NEW.id::text, '-', '') from 1 for 12);
        new_token := 'tk_' || encode(extensions.gen_random_bytes(18), 'hex');
        
        INSERT INTO public.accounts (
            account_id,
            token,
            email,
            password_hash,
            free_remaining,
            credits,
            free_used,
            processed_jobs,
            created_at,
            updated_at
        ) VALUES (
            new_acc_id,
            new_token,
            lower(NEW.email),
            '',
            1,
            0,
            false,
            '{}',
            now(),
            now()
        );
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, extensions, pg_temp;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_auth_user();


CREATE OR REPLACE FUNCTION public.handle_auth_user_deleted()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.email IS NOT NULL THEN
        DELETE FROM public.accounts WHERE email = lower(OLD.email);
    END IF;
    RETURN OLD;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp;

DROP TRIGGER IF EXISTS on_auth_user_deleted ON auth.users;
CREATE TRIGGER on_auth_user_deleted
    AFTER DELETE ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_auth_user_deleted();


CREATE OR REPLACE FUNCTION public.handle_auth_user_updated()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.email IS DISTINCT FROM OLD.email AND OLD.email IS NOT NULL THEN
        UPDATE public.accounts
        SET email = lower(NEW.email),
            updated_at = now()
        WHERE email = lower(OLD.email);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp;

DROP TRIGGER IF EXISTS on_auth_user_updated ON auth.users;
CREATE TRIGGER on_auth_user_updated
    AFTER UPDATE OF email ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_auth_user_updated();
