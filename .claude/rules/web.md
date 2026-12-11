---
paths:
  - "web/**"
---

# Reglas para desarrollo en `web/`

- Usa HTML5 semántico (`header`, `main`, `section`, `footer`) y CSS limpio y responsivo sin dependencias innecesarias.
- Todo recurso interactivo debe ser accesible por teclado y tener etiquetas claras (`aria-label` o `label` asociados).
- No incrustes secretos, tokens ni rutas absolutas locales en archivos estáticos.
- Tras crear o modificar archivos en `web/`, verifica que `.claude/web-manifest.json` se haya actualizado correctamente.