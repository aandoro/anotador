---
name: supabase-migrations
description: >-
  Usa esta skill al crear o modificar tablas, columnas, índices, funciones RPC
  o políticas RLS en Supabase dentro de backend/supabase/migrations/.
---

# Migraciones SQL Idempotentes en Supabase (`supabase-migrations`)

Convenciones reales de `backend/supabase/` para que cualquier cambio de base de datos sea seguro, repetible y consistente con el código Python.

## 1. Ubicación y Nombre de Archivo
- Crea nuevas migraciones en: `backend/supabase/migrations/YYYYMMDD_<slug_en_snake_case>.sql`.
- No edites migraciones históricas ya aplicadas; crea siempre una migración nueva incremental.
- Agrega al inicio un comentario breve indicando el propósito y que debe aplicarse manualmente en el SQL Editor de Supabase (referenciando `backend/README.md`).

## 2. Reglas de SQL Idempotente
- Tablas nuevas: `CREATE TABLE IF NOT EXISTS public.<tabla> (...);`
- Columnas nuevas: `ALTER TABLE public.<tabla> ADD COLUMN IF NOT EXISTS <col> <tipo> ...;`
- Índices: `CREATE INDEX IF NOT EXISTS idx_<tabla>_<cols> ON public.<tabla> (...);`
- Funciones RPC: `CREATE OR REPLACE FUNCTION public.<nombre>(...) ... LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$ ... $$;`
- Políticas RLS: verifica/elimina con `DROP POLICY IF EXISTS` antes de `CREATE POLICY`, o envuelve en bloques `DO $$ ... $$` idempotentes, y habilita RLS con `ALTER TABLE public.<tabla> ENABLE ROW LEVEL SECURITY;`.
- No incluyas secretos, tokens ni datos personales reales en el SQL.

## 3. Sincronización con el Backend Python
Después de redactar la migración, verifica consistencia en el mismo cambio:
1. `backend/app/models/`: actualiza entidades de dominio con los nuevos campos y tipos (incluyendo `Optional` si son nullable).
2. `backend/app/repositories/`: actualiza selects, inserts, updates y llamadas RPC.
3. `backend/app/schemas/`: actualiza Request/Response Pydantic solo si el contrato HTTP cambia.
4. `backend/tests/`: actualiza mocks y agrega assertions para los nuevos campos o valores `NULL`/por defecto.
5. Deja nota explícita en el resumen de entrega / `/tmp/pr_summary.md` indicando que existe una migración SQL nueva para aplicar en Supabase.
