# Repositorio de Skills del Proyecto (ForgiaLab)

Esta carpeta contiene las **Skills** (habilidades y procedimientos especializados) compartidas entre **Antigravity** y **Gemini CLI**.

Ambas herramientas descubren automáticamente cualquier habilidad ubicada en `.agents/skills/<nombre-skill>/SKILL.md` mediante **Progressive Disclosure** (cargan únicamente el nombre y la descripción en el contexto inicial, y leen el procedimiento completo solo cuando la tarea coincide).

---

## Índice de Skills Activas

| Skill | Ruta | Cuándo se activa |
| :--- | :--- | :--- |
| **`issue-workflow`** | `.agents/skills/issue-workflow/SKILL.md` | Al tomar, analizar o implementar una issue de GitHub (modo interactivo o CI autónomo con `ai-ready`). |
| **`backend-fastapi-layers`** | `.agents/skills/backend-fastapi-layers/SKILL.md` | Al crear, modificar o depurar código/tests en `backend/` (FastAPI en 4 capas, Pydantic v2, `pytest`). |
| **`frontend-flutter-provider`** | `.agents/skills/frontend-flutter-provider/SKILL.md` | Al crear, modificar o depurar pantallas, widgets, providers, datasources o tests en `frontend/`. |
| **`supabase-migrations`** | `.agents/skills/supabase-migrations/SKILL.md` | Al crear o modificar tablas, índices, funciones RPC o RLS en `backend/supabase/migrations/`. |
| **`code-review-qa`** | `.agents/skills/code-review-qa/SKILL.md` | Cuando `reviewer` audita un `git diff`, implementación o Pull Request. |

---

## Estructura de una Skill

Cada skill debe tener su propio subdirectorio con un archivo obligatorio `SKILL.md`:

```text
.agents/skills/<nombre-skill>/
├── SKILL.md            # [Obligatorio] Instrucciones y frontmatter YAML
├── scripts/            # [Opcional] Scripts auxiliares ejecutables (Bash, Python)
├── examples/           # [Opcional] Ejemplos de referencia y snippets
├── resources/          # [Opcional] Plantillas, esquemas o assets
└── references/         # [Opcional] Documentación extendida o manuales detallados
```

---

## Plantilla para `SKILL.md`

```markdown
---
name: nombre-de-la-skill
description: >-
  Describe con precisión qué hace esta skill y cuándo debe usarla el agente.
  Escribe en tercera persona.
---

# Nombre de la Skill

Instrucciones claras y paso a paso para que el agente ejecute el procedimiento.

## Procedimiento

1. Paso 1...
2. Paso 2...
```

---

## Buenas Prácticas

1. **Nombre único**: usa minúsculas y guiones (ej. `backend-fastapi-layers`).
2. **Descripción precisa**: el campo `description` define cuándo el orquestador activa la skill.
3. **Progressive Disclosure**: mantén `SKILL.md` conciso. Mueve documentación extensa a `references/` y enlázala con rutas relativas.
