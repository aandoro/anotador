# ForgiaLab API - Backend

Backend en FastAPI para **ForgiaLab**, estructurado modularmente con tipado estricto, esquemas Pydantic v2 y configuración por entornos.

## Prerrequisitos
- Python 3.10 o superior (recomendado 3.11+)

## Instalación y Puesta en Marcha

### 1. Crear y activar el entorno virtual
En Windows (PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\activate.bat
```

En Linux / macOS:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Instalar dependencias
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configurar variables de entorno
```powershell
# En Windows PowerShell:
Copy-Item .env.example .env

# En Linux / macOS:
cp .env.example .env
```

### 4. Iniciar el servidor de desarrollo
```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 5. Documentación Interactiva y Health Check
- Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- ReDoc: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
- Health Check: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)

## Ejecutar Pruebas Automatizadas
```bash
pytest -v
```

## Despliegue en Render
1. Blueprint: [`render.yaml`](../render.yaml) en la raíz del monorepo (Docker context `backend/`).
2. Secretos y URLs (`SUPABASE_*`, `BACKEND_CORS_ORIGINS`) se cargan **solo** en el dashboard de Render; no van en el repo.
3. Después de publicar el frontend en Vercel, setear `BACKEND_CORS_ORIGINS` con esa URL.
4. Health check: `GET /api/v1/health`.

Detalle completo: [`docs/despliegue_cloud_y_pwa.md`](../docs/despliegue_cloud_y_pwa.md).

### Coach, routine, and PR migration

Routine versions and coach-code linking use a manually applied Supabase migration.
Before deploying the backend/frontend changes:

1. Back up the Supabase database and confirm the current relationship schema has
   been applied (`supabase/schema_trainer_athletes.sql`). This is the initial
   relationship schema, not the upgrade script for an existing installation.
2. For an existing database that already has the relationship schema, run only
   the incremental migration below. For a new database without that schema,
   apply `supabase/schema_trainer_athletes.sql` once first.
3. Open **Supabase Dashboard → SQL Editor**, paste and run
   `supabase/migrations/20261202_coach_routines.sql` against the intended project.
   The script is idempotent and can be safely re-run.
4. Run `supabase/migrations/20261204_routine_weeks_and_sets.sql` to add week,
   day, warm-up, and per-set prescriptions. It backfills existing routine entries
   by repeating their current prescription for each existing set.
5. Run `supabase/migrations/20261205_routine_edit_compare_and_swap.sql` to make
   coach edits reject stale versions atomically.
6. Run `supabase/migrations/20261206_athlete_edit_routine_sets.sql` to allow
   athletes to save edits to the sets of their own active routine version.
7. Verify that profile roles are limited to `admin`, `coach`, and `athlete`, that
   coach profiles have unique codes, and that `routine_versions`,
   `routine_exercises`, and `personal_records.routine_exercise_id` exist.
8. Deploy the backend (including `openpyxl`) and Flutter app after the migrations.

The migration converts legacy `trainer` roles to `coach`, cancels pending
email invitations without deleting their audit rows, and leaves relationship,
routine-version, and PR history intact. It does not introduce an automated
migration runner.

Public registration remains athlete-only. Administrators provision coach
accounts via the admin role endpoint; that operation assigns a permanent code.
Athletes link by entering the code in their profile. Coaches manage only routines
for their currently linked athletes.

Routine imports accept `.xlsx` files up to 5 MB. The first worksheet uses one
row per exercise: `Semana`, `Día`, `Sesión`, `Entrada en calor`, `Orden`,
`Ejercicio`, `Descanso entre series (min)`, `Notas`, followed by one or more groups of
`Serie N - KG`, `Serie N - Repeticiones`, and `Serie N - RPE`. The exporter
provides five set groups by default and includes the live exercise catalog on
`Catalogo_Ejercicios`. It also accepts the coach's visual layout with `SEMANA N`
and `Día N` headings, a session header, and series blocks with `KG`,
`Repeticiones`, and `RPE` subheaders; colors and cell styling are ignored.
Rest values such as `2'` in that layout are interpreted as minutes. The previous
nine-column format remains importable;
its single prescription is copied to each of its sets. Every successful import
activates a replacement routine, while prior versions remain inactive. In the
new format, exercise names are accepted as entered; the catalog dropdown is a
convenience rather than a restriction. Coaches can edit the active routine in
the app's table; saving sends `PUT /api/v1/trainers/athletes/{athlete_id}/routine`
with the current version ID, creates a new active version, and leaves the prior
version inactive. Athletes can also edit the sets of their active routine via
`PUT /api/v1/trainers/routine/active/sets` using the current version ID,
creating a new active version while preserving coach-defined exercise metadata.
Stale edits are rejected with HTTP 409.
