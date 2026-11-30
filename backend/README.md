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

### Relaciones atleta-entrenador

Antes de habilitar invitaciones, respalda `public.profiles` y ejecuta manualmente
[`supabase/schema_trainer_athletes.sql`](supabase/schema_trainer_athletes.sql) en el
SQL Editor de Supabase. Configura `FRONTEND_AUTH_CALLBACK_URL` y las variables
`SMTP_*` del `.env.example` en el backend. Supabase Auth `generate_link` solo
genera el enlace: el backend lo entrega usando este SMTP, independiente del
mailer configurado en el dashboard de Supabase. Agrega el callback web a las
URLs permitidas de redirect de Supabase Auth. El rol
`trainer` se provisiona solo por administración/backend, nunca desde registro
público. Los enlaces requieren el callback web; la app aún no incluye asociación
de universal/app links para Android/iOS. Para SMTP SSL implícito (por ejemplo,
puerto 465), configura `SMTP_USE_SSL=true` y `SMTP_USE_TLS=false`; para STARTTLS
(por ejemplo, puerto 587), usa `SMTP_USE_TLS=true` y `SMTP_USE_SSL=false`.
Una respuesta exitosa indica que el relay aceptó el correo, no garantiza la
entrega en bandeja; revisa sus registros de entrega y spam si el mensaje no llega.
