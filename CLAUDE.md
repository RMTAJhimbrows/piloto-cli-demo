# Piloto CLI Demo — Gestor de Finanzas Personales (`gastos-cli`)

Aplicación en Python para registrar ingresos y gastos personales, calcular el balance neto y medir la tasa de ahorro, integrada con un entorno gobernado de Claude Code.

## Entorno y comandos (`uv`)
- Gestiona y ejecuta siempre Python con `uv` (`uv run ...`, `uv add ...`, `uv sync`). No uses `python` o `pytest` globales directamente.
- Ejecutar pruebas: `uv run pytest`
- Registrar movimiento: `uv run python -m gastos_cli.cli registrar <ingreso|gasto> <monto> <categoria> [descripcion]`
- Ver resumen financiero: `uv run python -m gastos_cli.cli resumen`
- Listar movimientos: `uv run python -m gastos_cli.cli listar`

## Estructura clave
- `src/gastos_cli/`: lógica de negocio (`modelo.py`), persistencia atómica en JSON (`almacenamiento.py`) y CLI (`cli.py`).
- `tests/`: pruebas unitarias con `pytest`.
- `datos/movimientos.json`: almacenamiento local de movimientos (no editar manualmente; usar la CLI o las herramientas MCP).
- `web/`: panel visual estático del resumen financiero.
- `servidor_mcp.py` y `.mcp.json`: servidor MCP `piloto-tools` con herramientas de proyecto y finanzas (`resumen_financiero`, `registrar_movimiento_financiero`).
- `.claude/`: reglas, skills, hooks deterministas, comandos y subagentes.