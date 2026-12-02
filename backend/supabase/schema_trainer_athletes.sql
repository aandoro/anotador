-- Initial schema for athlete/trainer relationships.
-- Existing installations should use the incremental scripts in migrations/.
-- Back up/export public.profiles before applying this script to existing data.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'athlete';

DO $$
DECLARE constraint_row RECORD;
BEGIN
    FOR constraint_row IN
        SELECT conname
        FROM pg_constraint
        WHERE conrelid = 'public.profiles'::regclass
          AND contype = 'c'
          AND pg_get_constraintdef(oid) ILIKE '%role%'
    LOOP
        EXECUTE format('ALTER TABLE public.profiles DROP CONSTRAINT %I', constraint_row.conname);
    END LOOP;
END $$;

-- This one explicitly confirmed trainer account is preserved; all other legacy
-- trainer values are converted without changing profiles or personal records.
UPDATE public.profiles
SET role = CASE
    WHEN lower(email) = 'kbeandoro@gmail.com' THEN 'trainer'
    WHEN role = 'trainer' OR role IS NULL
         OR role NOT IN ('admin', 'trainer', 'athlete') THEN 'athlete'
    ELSE role
END
WHERE role = 'trainer'
   OR role IS NULL
   OR role NOT IN ('admin', 'trainer', 'athlete')
   OR lower(email) = 'kbeandoro@gmail.com';

ALTER TABLE public.profiles
    ALTER COLUMN role SET DEFAULT 'athlete',
    ALTER COLUMN role SET NOT NULL;

ALTER TABLE public.profiles
    ADD CONSTRAINT profiles_role_check CHECK (role IN ('admin', 'trainer', 'athlete'));

CREATE TABLE IF NOT EXISTS public.trainer_athletes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trainer_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    athlete_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'ended')),
    ended_at TIMESTAMPTZ NULL,
    ended_by UUID NULL REFERENCES public.profiles(id),
    CONSTRAINT trainer_athletes_distinct_users CHECK (trainer_id <> athlete_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_trainer_athletes_active_athlete
    ON public.trainer_athletes (athlete_id) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS idx_trainer_athletes_trainer_active
    ON public.trainer_athletes (trainer_id, created_at DESC) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS idx_trainer_athletes_athlete_active
    ON public.trainer_athletes (athlete_id) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS public.trainer_invitations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trainer_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    email_normalized TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'cancelled', 'expired')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    accepted_at TIMESTAMPTZ NULL,
    accepted_athlete_id UUID NULL REFERENCES public.profiles(id),
    accepted_relationship_id UUID NULL REFERENCES public.trainer_athletes(id)
);
ALTER TABLE public.trainer_invitations
    ADD COLUMN IF NOT EXISTS accepted_relationship_id UUID
    REFERENCES public.trainer_athletes(id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_trainer_invitation_pending_email
    ON public.trainer_invitations (email_normalized)
    WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_trainer_invitation_expiry
    ON public.trainer_invitations (expires_at) WHERE status = 'pending';

CREATE TABLE IF NOT EXISTS public.trainer_unlink_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    relationship_id UUID NOT NULL REFERENCES public.trainer_athletes(id),
    requested_by UUID NOT NULL REFERENCES public.profiles(id),
    confirmer_id UUID NOT NULL REFERENCES public.profiles(id),
    recipient_email TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'confirmed', 'cancelled', 'expired')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    confirmed_at TIMESTAMPTZ NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_trainer_unlink_pending_relationship
    ON public.trainer_unlink_requests (relationship_id) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_trainer_unlink_expiry
    ON public.trainer_unlink_requests (expires_at) WHERE status = 'pending';

ALTER TABLE public.trainer_athletes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.trainer_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.trainer_unlink_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.personal_records ENABLE ROW LEVEL SECURITY;

-- Related trainers can read athlete summaries, but never discover the email
-- address through direct Supabase queries. The backend uses service_role.
REVOKE SELECT ON public.profiles FROM anon, authenticated;
GRANT SELECT (id, first_name, last_name, profile_image_url, role)
    ON public.profiles TO authenticated;

-- Rebuild the relevant policies so any older permissive policy cannot widen
-- access through PostgreSQL's OR-combination of permissive policies.
DO $$
DECLARE policy_row RECORD;
BEGIN
    FOR policy_row IN
        SELECT schemaname, tablename, policyname
        FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename IN ('profiles', 'personal_records')
    LOOP
        EXECUTE format(
            'DROP POLICY %I ON %I.%I',
            policy_row.policyname,
            policy_row.schemaname,
            policy_row.tablename
        );
    END LOOP;
END $$;

CREATE OR REPLACE FUNCTION public.is_related_athlete(p_athlete_id UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.trainer_athletes r
        JOIN public.profiles trainer ON trainer.id = r.trainer_id
        WHERE r.trainer_id = auth.uid()
          AND trainer.role = 'trainer'
          AND r.athlete_id = p_athlete_id
          AND r.status = 'active'
    )
$$;
REVOKE ALL ON FUNCTION public.is_related_athlete(UUID) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.is_related_athlete(UUID) TO authenticated;

CREATE OR REPLACE FUNCTION public.is_admin_user()
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.profiles
        WHERE id = auth.uid() AND role = 'admin'
    )
$$;
REVOKE ALL ON FUNCTION public.is_admin_user() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.is_admin_user() TO authenticated;

CREATE POLICY "profiles read own related or admin rows"
    ON public.profiles FOR SELECT TO authenticated
    USING (
        auth.uid() = id
        OR public.is_related_athlete(id)
        OR public.is_admin_user()
    );

CREATE POLICY "athletes read own records"
    ON public.personal_records FOR SELECT TO authenticated
    USING (auth.uid() = user_id);
CREATE POLICY "related trainers read athlete records"
    ON public.personal_records FOR SELECT TO authenticated
    USING (public.is_related_athlete(user_id));
CREATE POLICY "admins read all records"
    ON public.personal_records FOR SELECT TO authenticated
    USING (public.is_admin_user());
CREATE POLICY "athletes insert own records"
    ON public.personal_records FOR INSERT TO authenticated
    WITH CHECK (auth.uid() = user_id);
CREATE POLICY "athletes update own records"
    ON public.personal_records FOR UPDATE TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);
CREATE POLICY "athletes delete own records"
    ON public.personal_records FOR DELETE TO authenticated
    USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "relationship participants can read" ON public.trainer_athletes;
CREATE POLICY "relationship participants can read"
    ON public.trainer_athletes FOR SELECT TO authenticated
    USING (auth.uid() = trainer_id OR auth.uid() = athlete_id);

DROP POLICY IF EXISTS "invitation access is backend only" ON public.trainer_invitations;
CREATE POLICY "invitation access is backend only"
    ON public.trainer_invitations FOR ALL TO authenticated USING (false) WITH CHECK (false);
DROP POLICY IF EXISTS "unlink request access is backend only" ON public.trainer_unlink_requests;
CREATE POLICY "unlink request access is backend only"
    ON public.trainer_unlink_requests FOR ALL TO authenticated USING (false) WITH CHECK (false);

CREATE OR REPLACE FUNCTION public.accept_trainer_invitation(
    p_token_hash TEXT, p_athlete_id UUID, p_email TEXT
) RETURNS SETOF public.trainer_athletes
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public
AS $$
DECLARE
    invite public.trainer_invitations%ROWTYPE;
    created_relationship public.trainer_athletes%ROWTYPE;
BEGIN
    SELECT * INTO invite FROM public.trainer_invitations
    WHERE token_hash = p_token_hash
    FOR UPDATE;
    IF NOT FOUND OR invite.email_normalized <> lower(trim(p_email)) THEN
        RETURN;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.profiles
        WHERE id = p_athlete_id AND role = 'athlete'
          AND lower(email) = lower(trim(p_email))
    ) THEN
        RETURN;
    END IF;
    IF invite.status = 'accepted' THEN
        RETURN QUERY SELECT * FROM public.trainer_athletes
        WHERE id = invite.accepted_relationship_id
          AND athlete_id = p_athlete_id;
        RETURN;
    END IF;
    IF invite.status <> 'pending' OR invite.expires_at <= now() THEN
        RETURN;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.profiles
        WHERE id = invite.trainer_id AND role = 'trainer'
    ) THEN
        UPDATE public.trainer_invitations
        SET status = 'cancelled'
        WHERE id = invite.id AND status = 'pending';
        RETURN;
    END IF;
    INSERT INTO public.trainer_athletes (trainer_id, athlete_id)
    VALUES (invite.trainer_id, p_athlete_id)
    RETURNING * INTO created_relationship;
    UPDATE public.trainer_invitations
    SET status = 'accepted', accepted_at = now(), accepted_athlete_id = p_athlete_id,
        accepted_relationship_id = created_relationship.id
    WHERE id = invite.id;
    RETURN NEXT created_relationship;
END $$;
REVOKE ALL ON FUNCTION public.accept_trainer_invitation(TEXT, UUID, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.accept_trainer_invitation(TEXT, UUID, TEXT) TO service_role;

CREATE OR REPLACE FUNCTION public.confirm_trainer_unlink(
    p_token_hash TEXT, p_confirmer_id UUID, p_email TEXT
) RETURNS SETOF public.trainer_athletes
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public
AS $$
DECLARE
    request public.trainer_unlink_requests%ROWTYPE;
    ended_relationship public.trainer_athletes%ROWTYPE;
BEGIN
    SELECT * INTO request FROM public.trainer_unlink_requests
    WHERE token_hash = p_token_hash
    FOR UPDATE;
    IF NOT FOUND OR request.confirmer_id <> p_confirmer_id
       OR request.recipient_email <> lower(trim(p_email)) THEN
        RETURN;
    END IF;
    IF request.status = 'confirmed' THEN
        RETURN QUERY SELECT * FROM public.trainer_athletes
        WHERE id = request.relationship_id AND status = 'ended';
        RETURN;
    END IF;
    IF request.status <> 'pending' OR request.expires_at <= now() THEN
        RETURN;
    END IF;
    UPDATE public.trainer_athletes
    SET status = 'ended', ended_at = now(), ended_by = request.requested_by
    WHERE id = request.relationship_id AND status = 'active'
    RETURNING * INTO ended_relationship;
    IF NOT FOUND THEN
        RETURN;
    END IF;
    UPDATE public.trainer_unlink_requests
    SET status = 'confirmed', confirmed_at = now()
    WHERE id = request.id;
    RETURN NEXT ended_relationship;
END $$;
REVOKE ALL ON FUNCTION public.confirm_trainer_unlink(TEXT, UUID, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.confirm_trainer_unlink(TEXT, UUID, TEXT) TO service_role;

CREATE OR REPLACE FUNCTION public.admin_end_trainer_relationship(
    p_relationship_id UUID, p_admin_id UUID
) RETURNS SETOF public.trainer_athletes
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public
AS $$
DECLARE
    ended_relationship public.trainer_athletes%ROWTYPE;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM public.profiles WHERE id = p_admin_id AND role = 'admin'
    ) THEN
        RETURN;
    END IF;
    UPDATE public.trainer_athletes
    SET status = 'ended', ended_at = now(), ended_by = p_admin_id
    WHERE id = p_relationship_id AND status = 'active'
    RETURNING * INTO ended_relationship;
    IF NOT FOUND THEN
        RETURN;
    END IF;
    UPDATE public.trainer_unlink_requests
    SET status = 'cancelled'
    WHERE relationship_id = p_relationship_id AND status = 'pending';
    RETURN NEXT ended_relationship;
END $$;
REVOKE ALL ON FUNCTION public.admin_end_trainer_relationship(UUID, UUID) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.admin_end_trainer_relationship(UUID, UUID) TO service_role;
