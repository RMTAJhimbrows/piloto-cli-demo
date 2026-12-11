---
paths:
  - "src/gastos_cli/**"
  - "tests/**"
  - "servidor_mcp.py"
---

# Reglas de dominio financiero (`gastos-cli`)

- **Precisión monetaria:** usa `Decimal` con redondeo a 2 decimales (`ROUND_HALF_UP`). Nunca uses `float` para cálculos acumulados de dinero.
- **Validaciones obligatorias:** todo movimiento debe tener tipo `ingreso` o `gasto`, monto estrictamente mayor que `0`, categoría perteneciente a `CATEGORIAS_VALIDAS` y fecha en formato ISO `YYYY-MM-DD`.
- **Persistencia:** no sobrescribas ni edites `datos/movimientos.json` a mano; toda lectura o escritura debe pasar por `AlmacenMovimientos`.
- **Verificación:** tras cualquier cambio en `src/gastos_cli/` o `servidor_mcp.py`, ejecuta `uv run pytest` y confirma que todos los tests pasan antes de dar la tarea por terminada.