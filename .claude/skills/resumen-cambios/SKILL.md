---
name: resumen-cambios
description: Genera un resumen técnico estructurado de los cambios realizados en el repositorio (git diff / git status). Úsala al cerrar una tarea o preparar una entrega.
---

# Resumen de Cambios del Proyecto

Al resumir cambios realizados en `piloto-cli-demo`:

1. Inspecciona `git status` y `git diff` (y `git diff --staged` si aplica).
2. Agrupa los cambios por área:
   - **Código / Web**
   - **Configuración Claude Code** (`.claude/`, `CLAUDE.md`, `.mcp.json`)
   - **Dependencias / Entorno** (`pyproject.toml`, `uv.lock`)
3. Indica para cada archivo modificado qué cambió y qué impacto funcional tiene.
4. Señala si queda alguna validación pendiente con `uv run`.