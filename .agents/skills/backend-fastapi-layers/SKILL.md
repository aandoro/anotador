---
name: backend-fastapi-layers
description: >-
  Usa esta skill al crear, modificar o depurar endpoints, servicios,
  repositorios, modelos, schemas o tests dentro de backend/ en ForgiaLab
  (FastAPI, Pydantic v2, Supabase y pytest).
---

# Arquitectura Backend en 4 Capas (`backend-fastapi-layers`)

Sigue estas convenciones reales de `backend/` al implementar cualquier cambio en Python.

## 1. Mapa de Capas y Reglas Estrictas

| Capa | Ruta | Responsabilidad Permitida | Prohibido |
| :--- | :--- | :--- | :--- |
| **API / Router** | `backend/app/api/v1/endpoints/<recurso>.py` | Enrutamiento HTTP, `Depends(...)`, validación de `schemas/`, status codes y registro en `backend/app/api/v1/router.py`. | Lógica de negocio, queries, imports de `supabase`, `app.core.supabase` o `app.repositories`. |
| **Service** | `backend/app/services/<recurso>_service.py` | Reglas de negocio, validaciones de dominio, `HTTPException` semánticos, orquestación y `get_<recurso>_service()`. | Imports de `supabase` / `app.core.supabase`, llamadas a `get_supabase_client()` o `.table()`. |
| **Repository** | `backend/app/repositories/<recurso>_repository.py` | Única capa que interactúa con Supabase/Storage y `get_<recurso>_repository()`. Retorna entidades de `app/models/`. | Reglas de negocio, `HTTPException` de dominio complejo o acoplamiento HTTP. |
| **Models** | `backend/app/models/<recurso>.py` | Entidades de dominio Pydantic desacopladas del transporte HTTP. | Lógica de acceso a DB o FastAPI. |
| **Schemas** | `backend/app/schemas/<recurso>.py` | DTOs Pydantic v2 para Request/Response HTTP (`snake_case`). | Queries o dependencias de DB. |
| **Utils** | `backend/app/utils/<tema>.py` | Helpers puros reutilizables sin estado. | Estado mutable global o acceso a DB. |

## 2. Patrones Reales del Repositorio
- **Inyección de dependencias**:
  - Endpoints reciben `service: XService = Depends(get_x_service)` y usuario autenticado mediante dependencias de `app/core/security.py` (ej. `require_records_user`).
  - Servicios aceptan repositorios opcionales en `__init__(self, repo: XRepo = None): self.repo = repo or get_x_repo()` para facilitar mocking en tests.
- **Llamadas asíncronas sin bloquear el event loop**:
  - El cliente de Supabase es síncrono: invoca métodos de repositorio desde servicios `async` usando `await asyncio.to_thread(self.repo.metodo, arg1, arg2)`.
- **Errores semánticos**: usa `fastapi.HTTPException` con `status.HTTP_400_BAD_REQUEST`, `401`, `403`, `404`, `422` o `500` según corresponda.
- **Configuración**: lee variables de entorno desde `app/core/config.py` (nunca hardcodees URLs o keys).

## 3. Pruebas Deterministas (`backend/tests/`)
- Crea o actualiza `backend/tests/test_<modulo>.py`.
- Inyecta repositorios fake/mock o usa `app.dependency_overrides` con `httpx` / `TestClient` — **nunca** dependas de Supabase real ni red externa.
- Verifica tanto el camino feliz como errores de validación, permisos y códigos HTTP.

## 4. Verificación Obligatoria
Ejecuta desde `backend/`:
```bash
python3 -m pytest -q tests/test_<modulo>.py tests/test_architecture_layers.py
```
Si hay dudas de impacto transversal, ejecuta la suite completa `python3 -m pytest -q`.
