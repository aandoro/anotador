-- Idempotent migration for flexible coach prescriptions (rep ranges, optional KG/RPE),
-- interactive athlete completion tracking, lineage preservation across immutable versions,
-- superseries/triseries stable ordering (position), and lineage-linked automatic PR sync.
-- Apply manually in Supabase SQL Editor; see backend/README.md.

ALTER TABLE public.routine_exercises
    ALTER COLUMN weight_kg DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS lineage_id UUID NOT NULL DEFAULT gen_random_uuid(),
    ADD COLUMN IF NOT EXISTS position INTEGER NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_routine_exercises_version_sort_position
    ON public.routine_exercises (routine_version_id, week_number, day_number, sort_order, position);

ALTER TABLE public.personal_records
    ADD COLUMN IF NOT EXISTS routine_exercise_lineage_id UUID NULL;

CREATE INDEX IF NOT EXISTS idx_personal_records_user_routine_lineage
    ON public.personal_records (user_id, routine_exercise_lineage_id)
    WHERE routine_exercise_lineage_id IS NOT NULL;

CREATE OR REPLACE FUNCTION public.activate_routine_version(
    p_athlete_id UUID, p_created_by UUID, p_exercises JSONB
) RETURNS SETOF public.routine_versions
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public
AS $$
DECLARE next_version INTEGER;
DECLARE new_version public.routine_versions%ROWTYPE;
DECLARE exercise JSONB;
DECLARE exercise_pos INTEGER := 0;
BEGIN
    IF jsonb_typeof(p_exercises) <> 'array' OR jsonb_array_length(p_exercises) = 0 THEN
        RAISE EXCEPTION 'At least one routine exercise is required';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(p_athlete_id::text, 0));
    IF NOT EXISTS (SELECT 1 FROM public.profiles WHERE id = p_athlete_id AND role = 'athlete') THEN
        RAISE EXCEPTION 'Athlete not found';
    END IF;
    IF p_created_by IS DISTINCT FROM p_athlete_id AND NOT EXISTS (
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
        exercise_pos := exercise_pos + 1;
        INSERT INTO public.routine_exercises (
            routine_version_id, week_number, day_number, day, sort_order,
            exercise_name, sets, repetitions, weight_kg, rir_rpe,
            rest_seconds, notes, warmup_notes, set_details,
            completed_at, lineage_id, position
        ) VALUES (
            new_version.id,
            COALESCE((exercise->>'week_number')::INTEGER, 1),
            COALESCE((exercise->>'day_number')::INTEGER, 1),
            exercise->>'day',
            (exercise->>'sort_order')::INTEGER,
            exercise->>'exercise_name',
            (exercise->>'sets')::INTEGER,
            (exercise->>'repetitions')::INTEGER,
            NULLIF(exercise->>'weight_kg', '')::NUMERIC,
            NULLIF(exercise->>'rir_rpe', '')::NUMERIC,
            NULLIF(exercise->>'rest_seconds', '')::INTEGER,
            exercise->>'notes',
            exercise->>'warmup_notes',
            COALESCE(exercise->'set_details', '[]'::jsonb),
            NULLIF(exercise->>'completed_at', '')::TIMESTAMPTZ,
            COALESCE(NULLIF(exercise->>'lineage_id', '')::UUID, gen_random_uuid()),
            exercise_pos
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
