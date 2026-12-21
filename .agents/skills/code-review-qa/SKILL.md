---
name: code-review-qa
description: >-
  Usa esta skill cuando el subagente reviewer audite un git diff, una
  implementación recién hecha o un Pull Request contra criterios de aceptación,
  arquitectura, seguridad y pruebas en ForgiaLab.
---

# Checklist de Auditoría QA (`code-review-qa`)

Usa esta guía en cada revisión. **No edites código productivo**: audita, ejecuta verificaciones de lectura/tests y emite un dictamen accionable.

## 1. Inspección Inicial
1. Revisa `git status` y `git diff --stat` para confirmar que solo se tocaron archivos dentro del alcance de la tarea/issue.
2. Inspecciona `git diff` completo. Verifica que no existan archivos temporales (`agent_log.txt`, `issue_body.md`, `.env`, claves privadas).

## 2. Checklist Bloqueante (`🔴 Crítico`)
- **Criterios de aceptación**: cada criterio pedido en la issue/especificación está cumplido y verificable.
- **Capas backend (`backend/app/`)**:
  - `api/` no contiene lógica de negocio ni importa `app.repositories`, `app.core.supabase` o `supabase`, ni usa `.table()`.
  - `services/` no importa `supabase` / `app.core.supabase` ni llama a `get_supabase_client()` o `.table()`.
  - Métodos `async` que invocan repositorios síncronos usan `asyncio.to_thread(...)`.
  - `repositories/` no implementa reglas de negocio.
- **Seguridad**:
  - Sin credenciales, API keys, tokens JWT reales ni URLs hardcodeadas.
  - Entradas validadas (Pydantic en backend, validación básica en frontend) y errores semánticos (`HTTPException`).
  - Migraciones SQL (si hay) son idempotentes y mantienen `SET search_path = public` en funciones `SECURITY DEFINER`.
- **Tests**: existen tests deterministas (sin red externa en vivo) para la lógica nueva o modificada, y pasan sin errores.

## 3. Checklist Recomendado (`🟡 Medio` / `🟢 Bajo`)
- **Frontend (`frontend/`)**:
  - Controladores, `FocusNode`, `AnimationController` y `StreamSubscription` cerrados en `dispose()`.
  - Uso de `Provider`, `ApiClient`, `ApiEndpoints`, `AppTheme` y separación `data`/`domain`/`presentation`.
  - Estados de carga, error, vacío y diseño responsive (`< 600px` / `>= 600px`).
  - `flutter analyze` limpio.
- **Calidad general**: tipado fuerte (evitar `Any` / `dynamic` innecesarios), funciones acotadas y sin código muerto ni cambios no pedidos.

## 4. Verificación por Módulo Afectado
- Si cambió `backend/`: `cd backend && python3 -m pytest -q <tests_afectados> tests/test_architecture_layers.py` (o `pytest -q`).
- Si cambió `frontend/`: `cd frontend && flutter analyze && flutter test <test_afectado>`.

## 5. Formato del Dictamen
1. **Estado**: `[APROBADO]` (sin hallazgos críticos) | `[CAMBIOS REQUERIDOS]` (hallazgos críticos/medios accionables) | `[RECHAZADO]` (viola arquitectura o alcance gravemente).
2. **Matriz de Criterios**: tabla `Criterio | Estado | Observación`.
3. **Hallazgos por Severidad**: lista con `🔴`, `🟡` y `🟢`.
4. **Snippets Concretos**: archivo, ubicación aproximada y código sugerido para cada corrección requerida.
