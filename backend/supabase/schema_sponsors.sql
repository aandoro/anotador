CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS public.sponsors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    tagline TEXT NULL,
    image_url TEXT NOT NULL,
    target_url TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    click_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sponsors_active_created_at
    ON public.sponsors (created_at DESC) WHERE is_active = TRUE;

ALTER TABLE public.sponsors ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE policy_row RECORD;
BEGIN
    FOR policy_row IN
        SELECT policyname
        FROM pg_policies
        WHERE schemaname = 'public' AND tablename = 'sponsors'
    LOOP
        EXECUTE format('DROP POLICY %I ON public.sponsors', policy_row.policyname);
    END LOOP;
END $$;

CREATE POLICY "public can read active sponsors"
    ON public.sponsors FOR SELECT TO anon, authenticated
    USING (is_active = TRUE);

REVOKE ALL ON public.sponsors FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.sponsors TO anon, authenticated;
GRANT ALL ON public.sponsors TO service_role;

CREATE OR REPLACE FUNCTION public.increment_sponsor_click(p_sponsor_id UUID)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    updated_click_count INTEGER;
BEGIN
    UPDATE public.sponsors
    SET click_count = click_count + 1
    WHERE id = p_sponsor_id
    RETURNING click_count INTO updated_click_count;

    RETURN updated_click_count;
END;
$$;

REVOKE ALL ON FUNCTION public.increment_sponsor_click(UUID) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.increment_sponsor_click(UUID) TO service_role;

INSERT INTO public.sponsors (name, tagline, image_url, target_url)
SELECT
    'Marca aliada de prueba',
    'Suplementación oficial',
    'https://example.com/sponsor-logo.png',
    'https://example.com/'
WHERE NOT EXISTS (
    SELECT 1 FROM public.sponsors WHERE name = 'Marca aliada de prueba'
);
