CREATE OR REPLACE FUNCTION public.activate_routine_version_if_current(
    p_athlete_id UUID,
    p_created_by UUID,
    p_expected_version_id UUID,
    p_exercises JSONB
) RETURNS SETOF public.routine_versions
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public
AS $$
DECLARE active_version_id UUID;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended(p_athlete_id::text, 0));
    SELECT id INTO active_version_id
    FROM public.routine_versions
    WHERE athlete_id = p_athlete_id AND is_active
    LIMIT 1;
    IF active_version_id IS DISTINCT FROM p_expected_version_id THEN
        RAISE EXCEPTION 'Routine version is no longer active'
            USING ERRCODE = '40001';
    END IF;
    RETURN QUERY
    SELECT *
    FROM public.activate_routine_version(
        p_athlete_id,
        p_created_by,
        p_exercises
    );
END $$;

REVOKE ALL ON FUNCTION public.activate_routine_version_if_current(UUID, UUID, UUID, JSONB)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.activate_routine_version_if_current(UUID, UUID, UUID, JSONB)
    TO service_role;
