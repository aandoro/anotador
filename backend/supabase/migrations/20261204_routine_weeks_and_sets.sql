ALTER TABLE public.routine_exercises
    ADD COLUMN IF NOT EXISTS week_number INTEGER NOT NULL DEFAULT 1
        CHECK (week_number > 0),
    ADD COLUMN IF NOT EXISTS day_number INTEGER NOT NULL DEFAULT 1
        CHECK (day_number > 0),
    ADD COLUMN IF NOT EXISTS warmup_notes TEXT NULL,
    ADD COLUMN IF NOT EXISTS set_details JSONB NOT NULL DEFAULT '[]'::jsonb;

WITH ordered_days AS (
    SELECT id, dense_rank() OVER (
        PARTITION BY routine_version_id ORDER BY day
    ) AS day_number
    FROM public.routine_exercises
    WHERE set_details = '[]'::jsonb
)
UPDATE public.routine_exercises AS exercise
SET day_number = ordered_days.day_number
FROM ordered_days
WHERE exercise.id = ordered_days.id;

UPDATE public.routine_exercises AS exercise
SET set_details = (
    SELECT jsonb_agg(
        jsonb_build_object(
            'set_number', set_number,
            'weight_kg', exercise.weight_kg,
            'repetitions', exercise.repetitions,
            'rir_rpe', exercise.rir_rpe
        )
        ORDER BY set_number
    )
    FROM generate_series(1, exercise.sets) AS series(set_number)
)
WHERE exercise.set_details = '[]'::jsonb;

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
            routine_version_id, week_number, day_number, day, sort_order,
            exercise_name, sets, repetitions, weight_kg, rir_rpe,
            rest_seconds, notes, warmup_notes, set_details
        ) VALUES (
            new_version.id,
            COALESCE((exercise->>'week_number')::INTEGER, 1),
            COALESCE((exercise->>'day_number')::INTEGER, 1),
            exercise->>'day',
            (exercise->>'sort_order')::INTEGER,
            exercise->>'exercise_name',
            (exercise->>'sets')::INTEGER,
            (exercise->>'repetitions')::INTEGER,
            (exercise->>'weight_kg')::NUMERIC,
            NULLIF(exercise->>'rir_rpe', '')::NUMERIC,
            NULLIF(exercise->>'rest_seconds', '')::INTEGER,
            exercise->>'notes',
            exercise->>'warmup_notes',
            COALESCE(exercise->'set_details', '[]'::jsonb)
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
