---
description: Ejecuta una revisión integral del proyecto usando el subagente revisor-calidad, herramientas MCP y resumen final.
argument-hint: "[alcance opcional, ej. web/ o servidor_mcp.py]"
---

Realiza una revisión completa del estado actual del proyecto${ARGUMENTS:+ enfocada en: $ARGUMENTS}.

Sigue estos pasos en orden:
1. Consulta la herramienta MCP `estado_proyecto` de `piloto-tools` para confirmar la estructura actual de `.claude/` y `web/`.
2. Delega una auditoría técnica al subagente `revisor-calidad` sobre los archivos modificados o el alcance indicado.
3. Si todo está correcto, aplica la skill `resumen-cambios` para entregar un resumen final claro y accionable.