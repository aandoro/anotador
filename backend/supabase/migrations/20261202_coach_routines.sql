-- Idempotent coach-code, routine-version, and PR linkage migration.
-- Apply manually in Supabase SQL Editor; see backend/README.md.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS coach_code TEXT;

DO $$
DECLARE item RECORD;
BEGIN
    FOR item IN
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'public.profiles'::regclass AND contype = 'c'
          AND pg_get_constraintdef(oid) ILIKE '%role%'
    LOOP
        EXECUTE format('ALTER TABLE public.profiles DROP CONSTRAINT %I', item.conname);
    END LOOP;
END $$;

UPDATE public.profiles SET role = 'coach' WHERE role = 'trainer';
UPDATE public.profiles SET role = 'athlete'
WHERE role IS NULL OR role NOT IN ('admin', 'coach', 'athlete');
ALTER TABLE public.profiles ALTER COLUMN role SET DEFAULT 'athlete';
ALTER TABLE public.profiles ALTER COLUMN role SET NOT NULL;
ALTER TABLE public.profiles ADD CONSTRAINT profiles_role_check
    CHECK (role IN ('admin', 'coach', 'athlete'));

CREATE UNIQUE INDEX IF NOT EXISTS uq_profiles_coach_code
    ON public.profiles (coach_code) WHERE coach_code IS NOT NULL;
UPDATE public.profiles
SET coach_code = 'MIO-' || upper(substr(replace(id::text, '-', ''), 1, 8))
WHERE role = 'coach' AND coach_code IS NULL;

CREATE OR REPLACE FUNCTION public.prevent_coach_code_change()
RETURNS TRIGGER LANGUAGE plpgsql SET search_path = public
AS $$
BEGIN
    IF OLD.coach_code IS NOT NULL AND NEW.coach_code IS DISTINCT FROM OLD.coach_code THEN
        RAISE EXCEPTION 'Coach codes are permanent';
    END IF;
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS profiles_coach_code_permanent ON public.profiles;
CREATE TRIGGER profiles_coach_code_permanent
    BEFORE UPDATE OF coach_code ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.prevent_coach_code_change();

-- Email-based public invitations are retired. Preserve their audit history.
UPDATE public.trainer_invitations
SET status = 'cancelled'
WHERE status = 'pending';

CREATE OR REPLACE FUNCTION public.is_related_athlete(p_athlete_id UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.trainer_athletes r
        JOIN public.profiles coach ON coach.id = r.trainer_id
        WHERE r.trainer_id = auth.uid() AND coach.role = 'coach'
          AND r.athlete_id = p_athlete_id AND r.status = 'active'
    )
$$;

CREATE TABLE IF NOT EXISTS public.routine_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    athlete_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    version_number INTEGER NOT NULL CHECK (version_number > 0),
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_by UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    UNIQUE (athlete_id, version_number)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_routine_versions_one_active
    ON public.routine_versions (athlete_id) WHERE is_active;
CREATE INDEX IF NOT EXISTS idx_routine_versions_athlete
    ON public.routine_versions (athlete_id, version_number DESC);

CREATE TABLE IF NOT EXISTS public.routine_exercises (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    routine_version_id UUID NOT NULL REFERENCES public.routine_versions(id) ON DELETE RESTRICT,
    day TEXT NOT NULL CHECK (length(trim(day)) > 0),
    sort_order INTEGER NOT NULL CHECK (sort_order > 0),
    exercise_name TEXT NOT NULL,
    sets INTEGER NOT NULL CHECK (sets > 0),
    repetitions INTEGER NOT NULL CHECK (repetitions > 0),
    weight_kg NUMERIC NOT NULL CHECK (weight_kg >= 0),
    rir_rpe NUMERIC NULL,
    rest_seconds INTEGER NULL CHECK (rest_seconds >= 0),
    notes TEXT NULL
);
CREATE INDEX IF NOT EXISTS idx_routine_exercises_version_order
    ON public.routine_exercises (routine_version_id, day, sort_order);

ALTER TABLE public.personal_records
    ADD COLUMN IF NOT EXISTS routine_exercise_id UUID NULL
    REFERENCES public.routine_exercises(id) ON DELETE SET NULL;

ALTER TABLE public.trainer_athletes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.routine_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.routine_exercises ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "routine versions visible to owner coach or admin" ON public.routine_versions;
CREATE POLICY "routine versions visible to owner coach or admin"
    ON public.routine_versions FOR SELECT TO authenticated
    USING (athlete_id = auth.uid() OR public.is_related_athlete(athlete_id) OR public.is_admin_user());
DROP POLICY IF EXISTS "routine exercises visible to owner coach or admin" ON public.routine_exercises;
CREATE POLICY "routine exercises visible to owner coach or admin"
    ON public.routine_exercises FOR SELECT TO authenticated
    USING (EXISTS (
        SELECT 1 FROM public.routine_versions v
        WHERE v.id = routine_version_id
          AND (v.athlete_id = auth.uid() OR public.is_related_athlete(v.athlete_id) OR public.is_admin_user())
    ));

CREATE OR REPLACE FUNCTION public.link_athlete_with_coach_code(
    p_athlete_id UUID, p_coach_code TEXT
) RETURNS SETOF public.trainer_athletes
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public
AS $$
DECLARE coach_id UUID;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.profiles WHERE id = p_athlete_id AND role = 'athlete') THEN
        RETURN;
    END IF;
    SELECT id INTO coach_id FROM public.profiles
    WHERE coach_code = upper(trim(p_coach_code)) AND role = 'coach';
    IF coach_id IS NULL THEN RETURN; END IF;
    IF EXISTS (SELECT 1 FROM public.trainer_athletes WHERE athlete_id = p_athlete_id AND status = 'active') THEN
        RETURN;
    END IF;
    RETURN QUERY INSERT INTO public.trainer_athletes (trainer_id, athlete_id)
        VALUES (coach_id, p_athlete_id) RETURNING *;
EXCEPTION WHEN unique_violation THEN
    RETURN;
END $$;
REVOKE ALL ON FUNCTION public.link_athlete_with_coach_code(UUID, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.link_athlete_with_coach_code(UUID, TEXT) TO service_role;

CREATE OR REPLACE FUNCTION public.activate_routine_version(
    p_athlete_id UUID, p_created_by UUID, p_exercises JSONB
) RETURNS SETOF public.routine_versions
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public
AS $$
DECLARE next_version INTEGER;
DECLARE new_version public.routine_versions%ROWTYPE;
DECLARE exercise JSONB;
BEGIN
    IF jsonb_typeof(p_exercises) <> 'array' OR jsonb_array_length(p_exercises) = 0 THEN
        RAISE EXCEPTION 'At least one routine exercise is required';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(p_athlete_id::text, 0));
    IF NOT EXISTS (SELECT 1 FROM public.profiles WHERE id = p_athlete_id AND role = 'athlete') THEN
        RAISE EXCEPTION 'Athlete not found';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.trainer_athletes r
        JOIN public.profiles coach ON coach.id = r.trainer_id
        WHERE r.trainer_id = p_created_by AND coach.role = 'coach'
          AND r.athlete_id = p_athlete_id AND r.status = 'active'
    ) THEN
        RAISE EXCEPTION 'Coach is not linked to this athlete';
    END IF;
    SELECT COALESCE(max(version_number), 0) + 1 INTO next_version
    FROM public.routine_versions WHERE athlete_id = p_athlete_id;
    INSERT INTO public.routine_versions (athlete_id, version_number, is_active, created_by)
    VALUES (p_athlete_id, next_version, false, p_created_by)
    RETURNING * INTO new_version;
    FOR exercise IN SELECT value FROM jsonb_array_elements(p_exercises)
    LOOP
        INSERT INTO public.routine_exercises (
            routine_version_id, day, sort_order, exercise_name, sets, repetitions,
            weight_kg, rir_rpe, rest_seconds, notes
        ) VALUES (
            new_version.id, exercise->>'day', (exercise->>'sort_order')::INTEGER,
            exercise->>'exercise_name', (exercise->>'sets')::INTEGER,
            (exercise->>'repetitions')::INTEGER, (exercise->>'weight_kg')::NUMERIC,
            NULLIF(exercise->>'rir_rpe', '')::NUMERIC,
            NULLIF(exercise->>'rest_seconds', '')::INTEGER, exercise->>'notes'
        );
    END LOOP;
    UPDATE public.routine_versions SET is_active = false
    WHERE athlete_id = p_athlete_id AND is_active;
    UPDATE public.routine_versions SET is_active = true WHERE id = new_version.id
    RETURNING * INTO new_version;
    RETURN NEXT new_version;
END $$;
REVOKE ALL ON FUNCTION public.activate_routine_version(UUID, UUID, JSONB) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.activate_routine_version(UUID, UUID, JSONB) TO service_role;
