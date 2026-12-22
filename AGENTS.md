# AGENTS.md - Sistema de Gestión y Orquestación del Proyecto (ForgiaLab)

Este documento define la arquitectura de agentes, las reglas de colaboración, los estándares de desarrollo y los protocolos operativos que rigen el desarrollo de **ForgiaLab (`anotador/`)** tanto en **Antigravity (modo interactivo)** como en **Gemini CLI / GitHub Actions (modo autónomo sobre issues)**.

---

## 1. Estructura del Proyecto

El repositorio está organizado como un monorepo modular:

```text
anotador/
├── AGENTS.md                        # Gobernanza raíz y reglas para los agentes
├── .agents/                         # Configuración de Antigravity y recursos compartidos
│   ├── agents/                      # Subagentes para Antigravity
│   │   ├── analista.md              # Análisis, arquitectura y criterios (solo lectura)
│   │   ├── backend-dev.md           # Especialista Backend (Python / FastAPI / Supabase)
│   │   ├── frontend-dev.md          # Especialista Frontend (Flutter / Provider)
│   │   └── reviewer.md              # Auditoría de código & QA (solo lectura + tests)
│   ├── skills/                      # Skills compartidas (Antigravity y Gemini CLI)
│   │   ├── README.md                # Guía e índice de skills
│   │   ├── issue-workflow/          # Protocolo de ejecución de issues
│   │   ├── backend-fastapi-layers/  # Arquitectura en 4 capas del backend
│   │   ├── frontend-flutter-provider/ # Convenciones Flutter + Provider
│   │   ├── supabase-migrations/     # Migraciones SQL idempotentes y RLS
│   │   └── code-review-qa/          # Checklist bloqueante de revisión QA
│   ├── hooks.json                   # Hooks de ciclo de vida para Antigravity
│   └── scripts/hooks/               # Scripts Python únicos para ambos entornos
│       ├── guard_tool.py            # PreToolUse / BeforeTool (seguridad)
│       ├── check_diff.py            # Stop / AfterAgent (diff, capas y secretos)
│       └── test_hooks.py            # Tests unitarios de los hooks
├── .gemini/                         # Configuración de Gemini CLI (CI autónomo)
│   ├── settings.json                # Carga AGENTS.md + hooks de Gemini CLI
│   └── agents/                      # Subagentes equivalentes con tool isolation
│       ├── analista.md
│       ├── backend-dev.md
│       ├── frontend-dev.md
│       └── reviewer.md
├── .github/
│   ├── ISSUE_TEMPLATE/              # Issue Forms (config, feature, bug)
│   └── workflows/ai-agent.yml       # Runner autónomo sobre issues ai-ready
├── backend/                         # API Backend en Python (FastAPI + Pydantic v2 + Supabase)
│   ├── app/
│   │   ├── api/v1/endpoints/        # Routers HTTP delgados
│   │   ├── services/                # Lógica de negocio pura
│   │   ├── repositories/            # Única capa con acceso a Supabase / DB
│   │   ├── models/                  # Entidades de dominio
│   │   ├── schemas/                 # DTOs Pydantic (Request/Response)
│   │   ├── utils/                   # Helpers sin estado
│   │   └── core/                    # Config, seguridad, cliente Supabase
│   ├── supabase/migrations/         # Migraciones SQL idempotentes
│   └── tests/                       # Suite pytest (incluye test_architecture_layers.py)
├── frontend/                        # App Frontend en Flutter (Dart + Provider)
│   ├── lib/core/                    # Constantes, layout, network, theme, utils, widgets
│   ├── lib/features/<modulo>/       # data/, domain/, presentation/
│   └── test/                        # Pruebas unitarias y de widgets
└── docs/                            # Documentación funcional y técnica
```

---

## 2. Roles, Modelos y Matriz de Responsabilidades

| Agente / Subagente | Modelo (Antigravity / Gemini CLI) | Permisos / Ámbito | Responsabilidades Clave |
| :--- | :---: | :--- | :--- |
| **Agente Principal (Orquestador)** | Sesión activa | Coordinación general, chat o issue CI | - Interpreta la solicitud o la issue asignada.<br>- Selecciona y coordina subagentes según ámbito (`backend`, `frontend`, `full-stack`, `docs/ci`).<br>- Consolida entregables finales y reportes. |
| **`analista`** (Subagente) | `pro` / `inherit` | Solo lectura (`read_file`, búsqueda, listado) | - Verifica completitud de la solicitud/issue (si faltan datos críticos, reporta bloqueo).<br>- Mapea solo los archivos relevantes.<br>- Define contratos API/UI, criterios de aceptación verificables y plan atómico. |
| **`backend-dev`** (Subagente) | `pro` / `inherit` | Lectura, escritura y shell en `backend/` | - Implementa endpoints, servicios, repositorios, modelos, schemas y utils en FastAPI.<br>- Escribe migraciones SQL idempotentes en `backend/supabase/migrations/`.<br>- Crea y ejecuta tests deterministas con `pytest`. |
| **`frontend-dev`** (Subagente) | `pro` / `inherit` | Lectura, escritura y shell en `frontend/` | - Implementa UI, providers (`ChangeNotifier`), datasources, modelos y entidades.<br>- Asegura diseño responsive (`< 600px` / `>= 600px`) y limpieza en `dispose()`.<br>- Ejecuta `flutter analyze` y `flutter test`. |
| **`reviewer`** (Subagente) | `flash` / `inherit` | Solo lectura + shell de verificación (sin escritura) | - Audita `git diff` contra los criterios de aceptación.<br>- Verifica capas backend, `dispose()` en Flutter, seguridad y tests.<br>- Emite dictamen: `[APROBADO]`, `[CAMBIOS REQUERIDOS]` o `[RECHAZADO]`. |

> **Nota sobre Gemini CLI**: los subagentes no pueden invocar otros subagentes (protección contra recursión) y usan `model: inherit` para heredar siempre el modelo activo seleccionado dinámicamente por el workflow de CI.

---

## 3. Ciclo de Vida de Desarrollo (2 Modos de Operación)

```mermaid
flowchart TD
    Source([Solicitud / Issue]) --> Mode{Modo}
    Mode -->|Interactivo| A1[analista: Especificación]
    A1 --> CP["Checkpoint: OK del Usuario"]
    CP -->|Aprobado| Dev1["backend-dev / frontend-dev"]
    Dev1 --> Rev1["reviewer: Dictamen QA"]
    Rev1 -->|Aprobado| Done1([Entrega al Usuario])

    Mode -->|Autónomo CI: label ai-ready| A2[Modo Compacto: evalúa issue]
    A2 -->|Falta info crítica| Block["Escribe /tmp/agent_blocked.md y sale sin editar"]
    A2 -->|Completa| Dev2["Implementa guiado por skills"]
    Dev2 --> Rev2["Auto-revisión code-review-qa + tests"]
    Rev2 -->|OK| Summary["Escribe /tmp/pr_summary.md -> CI verifica y abre PR"]
```

### 3.1. Modo Interactivo (Chat / Antigravity)
1. **Fase 1 — Análisis**: el orquestador invoca a `analista` para generar especificación técnica, contratos y criterios de aceptación.
2. **Fase 2 — Revisión y Aprobación del Usuario (Checkpoint Obligatorio)**: se presenta la especificación al usuario. **Regla estricta**: en modo interactivo no se delega implementación a `backend-dev` ni `frontend-dev` hasta recibir el **OK** explícito del usuario.
3. **Fase 3 — Implementación**: se delega al especialista correspondiente (`backend-dev` y/o `frontend-dev`; en paralelo para `full-stack` una vez cerrado el contrato).
4. **Fase 4 — Revisión QA**: se envía el diff y los criterios a `reviewer`. Si requiere cambios, vuelve al desarrollador correspondiente.
5. **Fase 5 — Entrega**: el orquestador presenta el resultado validado al usuario.

### 3.2. Modo Autónomo / Issue CI (GitHub Actions con etiqueta `ai-ready`)
- La etiqueta **`ai-ready`** colocada por el usuario equivale al **OK explícito** para iniciar la implementación sin esperar confirmación humana adicional.
- En el runner de CI (Free Tier), para cuidar los límites diarios de requests y TPM, el workflow ejecuta en **Modo Autónomo Compacto** (un único agente sin invocar subagentes, desactivados vía `~/.gemini/settings.json` solo en el runner). Los **4 subagentes** (`analista`, `backend-dev`, `frontend-dev`, `reviewer`) se mantienen activos en **Modo Interactivo** o cuando se habilite multi-agente con plan pago.
- Siguiendo la skill [`issue-workflow`](.agents/skills/issue-workflow/SKILL.md) (sección **Modo Compacto**):
  1. Evalúa la issue y sus comentarios previos leyendo solo los archivos estrictamente necesarios. Si detecta ambigüedad crítica no inferible, **no edita archivos**, escribe el motivo y preguntas concretas en `/tmp/agent_blocked.md` y termina.
  2. Activa la skill correspondiente al `scope` (`backend-fastapi-layers`, `supabase-migrations`, `frontend-flutter-provider`), implementa cambios mínimos y agrega/actualiza tests.
  3. Corre los tests/lint del módulo afectado y se auto-audita contra el checklist de `code-review-qa`.
  4. Escribe el resumen técnico para el PR en `/tmp/pr_summary.md`. **No** deja logs ni temporales dentro del repositorio.
  5. **No** ejecuta `git push`, ni cambia de rama, ni abre PR directamente; eso lo realiza de forma determinista el workflow de GitHub Actions tras ejecutar `check_diff.py` y los tests del módulo afectado.

---

## 4. Reglas Técnicas por Directorio

### 4.1. Backend (`backend/` - Python)
- **Stack**: Python 3.10+ (CI usa Python 3.12), FastAPI, Pydantic v2, Supabase, `pytest`, `httpx`.
- **Arquitectura obligatoria en 4 capas**:
  - `app/api/v1/endpoints/`: adaptadores HTTP delgados, validación con Schemas, `Depends`, status codes. **Prohibido importar `app.repositories`, `app.core.supabase` o `supabase`, o contener lógica de negocio/queries**.
  - `app/services/`: lógica de negocio pura, reglas de dominio, orquestación y `asyncio.to_thread` para llamadas síncronas a repositorios dentro de funciones `async`. **Prohibido acceder directamente a Supabase o `.table()`**.
  - `app/repositories/`: única capa autorizada para interactuar con Supabase/DB/Storage. Retorna entidades de `app/models/`.
  - `app/models/` y `app/schemas/`: entidades de dominio (`models/`) y DTOs Pydantic HTTP (`schemas/`).
  - `app/utils/`: helpers reutilizables sin estado.
  - `app/core/`: configuración (`.env`), seguridad JWT y cliente Supabase.
- **Migraciones**: SQL idempotente en `backend/supabase/migrations/YYYYMMDD_<slug>.sql` (ver skill `supabase-migrations`).
- **Verificación**: `python3 -m pytest -q` dentro de `backend/` (incluyendo `tests/test_architecture_layers.py`).
- **Seguridad**: prohibido versionar credenciales o archivos `.env`; usar `HTTPException` con códigos semánticos (400, 401, 403, 404, 422, 500).

### 4.2. Frontend (`frontend/` - Flutter)
- **Stack**: Dart & Flutter SDK estable, `provider` (`MultiProvider`, `ChangeNotifier`), `http`, `supabase_flutter`, `shared_preferences`, `google_fonts`.
- **Arquitectura**:
  - `lib/core/`: `constants/`, `layout/` (`AppShell`), `network/` (`ApiClient`), `theme/` (`AppTheme`), `utils/`, `widgets/`.
  - `lib/features/<modulo>/`: `data/` (datasources, models, repositories), `domain/` (entities), `presentation/` (providers, screens, widgets).
- **Diseño responsivo**: contemplar Mobile (`< 600px`) y Web/Desktop (`>= 600px`).
- **Gestión de recursos**: liberar controladores, suscripciones y streams en `dispose()`.
- **Verificación**: `flutter analyze` y `flutter test` dentro de `frontend/`.

### 4.3. Skills y Hooks
- **Skills compartidas (`.agents/skills/`)**: fuente única de procedimientos detallados para Antigravity y Gemini CLI mediante Progressive Disclosure (`issue-workflow`, `backend-fastapi-layers`, `frontend-flutter-provider`, `supabase-migrations`, `code-review-qa`).
- **Hooks livianos (2 controles deterministas)**:
  - **Guardrail de herramientas (`guard_tool.py`)**: registrado en `PreToolUse` (`.agents/hooks.json`) y `BeforeTool` (`.gemini/settings.json`). Bloquea `git push`, `git checkout/switch main|master`, `git reset --hard`, `git clean -fd`, `rm -rf` destructivos y lectura/escritura de `.env` (excepto `.env.example`) o claves privadas (`*.pem`, `*.key`, `*.pfx`, `*.keystore`, `*.jks`).
  - **Validador de diff al cierre (`check_diff.py`)**: registrado en `Stop` (`.agents/hooks.json`) y `AfterAgent` (`.gemini/settings.json`). Verifica archivos prohibidos (`agent_log.txt`, `issue_body.md`, `.env`), violaciones de capas backend mediante `ast` y posibles secretos hardcodeados en el diff. Incluye protección anti-bucle.

---

## 5. Protocolo de Comunicación entre Agentes

- Referenciar siempre archivos con rutas relativas al repo (`backend/app/...`, `frontend/lib/...`).
- Ningún desarrollador cambia contratos de API ni nombres de campos acordados sin coordinarlo con `analista` o reportarlo explícitamente.
- El `reviewer` debe fundamentar cada hallazgo con severidad (`Crítico`, `Medio`, `Bajo`) y un snippet concreto de corrección.
- Los nombres de campos entre Python (`snake_case`) y Dart (`camelCase`) deben quedar alineados en la especificación de `analista`.
