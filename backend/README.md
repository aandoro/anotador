# Mio API - Backend

Backend en FastAPI para el proyecto **Mio**, estructurado modularmente con tipado estricto, esquemas Pydantic v2 y configuración por entornos.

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
4. Verify that profile roles are limited to `admin`, `coach`, and `athlete`, that
   coach profiles have unique codes, and that `routine_versions`,
   `routine_exercises`, and `personal_records.routine_exercise_id` exist.
5. Deploy the backend (including `openpyxl`) and Flutter app after the migration.

The migration converts legacy `trainer` roles to `coach`, cancels pending
email invitations without deleting their audit rows, and leaves relationship,
routine-version, and PR history intact. It does not introduce an automated
migration runner.

Public registration remains athlete-only. Administrators provision coach
accounts via the admin role endpoint; that operation assigns a permanent code.
Athletes link by entering the code in their profile. Coaches manage only routines
for their currently linked athletes.

Routine imports accept `.xlsx` files up to 5 MB. The first worksheet uses the
columns `Día`, `Orden`, `Ejercicio`, `Series`, `Repeticiones`, `Peso (kg)`,
`RIR/RPE`, `Descanso (seg)`, and `Notas`; exports include the live exercise
catalog on `Catalogo_Ejercicios` and are generated from the active routine or a
blank template.
