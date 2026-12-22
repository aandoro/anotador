---
name: issue-workflow
description: >-
  Usa esta skill al tomar, analizar o implementar una issue de GitHub de
  ForgiaLab, tanto en modo interactivo (multi-agente) como en modo autónomo
  compacto (GitHub Actions Free Tier con etiqueta ai-ready).
---

# Protocolo de Ejecución de Issues (`issue-workflow`)

Esta skill define el procedimiento estándar para resolver una issue de GitHub de punta a punta respetando la gobernanza de [`AGENTS.md`](../../../AGENTS.md).

## Modos de Ejecución
- **Modo Multi-Agente (Interactivo / plan pago)**: coordina los 4 subagentes (`analista`, `backend-dev`, `frontend-dev`, `reviewer`).
- **Modo Compacto (CI Free Tier)**: resuelve la issue en **una sola sesión directa sin invocar subagentes** (`invoke_agent`, `analista`, `codebase_investigator`, `generalist`), ejecutando las mismas fases de análisis, implementación guiada por skills y auto-revisión con `code-review-qa`.

---

## 1. Preparación y Contexto Mínimo
1. Lee `AGENTS.md` (si no está ya inyectado en contexto).
2. Identifica de la issue (y comentarios adicionales):
   - **Ámbito (`scope`)**: `backend`, `frontend`, `full-stack` o `docs/ci`.
   - **Dependencias (`Depends-on`)**: verifica que ya estén resueltas.
   - **Criterios de Aceptación** y **Fuera de Alcance**.
3. **No escanees todo el repositorio**: lee solo los archivos referenciados o estrictamente relacionados con el módulo afectado.

## 2. Análisis
- **En Modo Multi-Agente**: delega al subagente **`analista`** la lectura puntual de los archivos involucrados y la especificación técnica.
- **En Modo Compacto (CI)**: realiza el mismo análisis directamente en la sesión actual, sin invocar subagentes.

Resultado esperado:
- **`BLOCKED`** (falta información crítica o hay contradicción no inferible en modo autónomo CI):
  - **No modifiques ningún archivo del repositorio.**
  - Escribe en `/tmp/agent_blocked.md` el motivo exacto y las preguntas concretas para el usuario.
  - Finaliza la ejecución de inmediato.
- **`READY`**:
  - En **modo interactivo**: presenta la especificación al usuario y espera su **OK** explícito antes de pasar al paso 3.
  - En **modo autónomo CI (`ai-ready`)**: la etiqueta `ai-ready` constituye el OK; continúa directamente al paso 3.

## 3. Implementación
- **En Modo Multi-Agente**:
  - `scope == backend`: delega a **`backend-dev`**.
  - `scope == frontend`: delega a **`frontend-dev`**.
  - `scope == full-stack`: una vez cerrado el contrato JSON (`snake_case` ↔ `camelCase`) por `analista`, delega a **`backend-dev`** y **`frontend-dev`** (pueden ejecutarse en paralelo).
  - `scope == docs/ci`: aplica directamente los cambios mínimos solicitados respetando las reglas del repo.
- **En Modo Compacto (CI)**:
  - Activa/sigue únicamente la skill correspondiente al `scope` (`backend-fastapi-layers`, `supabase-migrations`, `frontend-flutter-provider`).
  - Implementa cambios mínimos y agrega/actualiza tests deterministas del módulo afectado.

## 4. Revisión QA
- **En Modo Multi-Agente**:
  1. Delega al subagente **`reviewer`** con el `git diff` y los criterios de aceptación de la issue.
  2. Si el dictamen es `[CAMBIOS REQUERIDOS]` o `[RECHAZADO]`, reenvía únicamente los hallazgos bloqueantes/medios al especialista correspondiente y vuelve a validar (máximo **2 rondas** en modo autónomo; si persiste un hallazgo crítico, documenta en `/tmp/agent_blocked.md`).
- **En Modo Compacto (CI)**:
  1. Ejecuta lint/tests solo del módulo afectado.
  2. Auto-audita el `git diff` contra el checklist de `code-review-qa` (capas backend, `dispose()` en Flutter, seguridad, ausencia de archivos temporales y cobertura de criterios).
  3. Corrige cualquier hallazgo crítico antes de cerrar; si un bloqueo real impide completar la issue, regístralo en `/tmp/agent_blocked.md`.

## 5. Cierre y Resumen de PR (Modo Autónomo CI)
1. Asegúrate de **no** haber dejado logs ni archivos temporales dentro del repo (`agent_log.txt`, `issue_body.md`, `.env`, etc.).
2. Escribe en `/tmp/pr_summary.md` un resumen breve y estructurado en Markdown:
   - **Resumen de cambios**: lista de archivos y qué cambió.
   - **Criterios de aceptación**: checklist `- [x]` / `- [ ]` con evidencia.
   - **Verificación ejecutada**: comandos corridos (`pytest`, `flutter analyze`, `flutter test`) y su resultado real.
   - **Notas / Suposiciones** (si las hubo, o aviso si requiere aplicar una migración SQL manual en Supabase).
3. **No** ejecutes `git push`, ni cambies de rama, ni crees el PR manualmente; eso lo hace el workflow de GitHub Actions.
