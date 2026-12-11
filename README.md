# gastos-cli · Gestor de finanzas personales

Aplicación de línea de comandos en Python para registrar ingresos y gastos,
calcular el balance neto y la tasa de ahorro, con un panel web estático y un
servidor MCP (`piloto-tools`) para usarla desde Claude Code.

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)

## Puesta en marcha

```bash
uv sync
uv run pytest
```

### Datos

Los movimientos reales se guardan en `datos/movimientos.json`, que **no se
versiona** (son datos personales). Para probar con datos ficticios, copia el
ejemplo:

```bash
cp datos/movimientos.ejemplo.json datos/movimientos.json
```

O empieza de cero registrando tu primer movimiento: el archivo se crea solo.

## Uso

```bash
uv run python -m gastos_cli.cli registrar ingreso 1800 salario "Nómina"
uv run python -m gastos_cli.cli registrar gasto 45.50 alimentacion "Compra" --fecha 2026-12-10
uv run python -m gastos_cli.cli resumen
uv run python -m gastos_cli.cli listar --tipo gasto
uv run python -m gastos_cli.cli exportar-web
```

Categorías válidas: `salario`, `freelance`, `vivienda`, `alimentacion`,
`transporte`, `ocio`, `suscripciones`, `ahorro`, `otros`.

## Panel web

Abre `web/index.html` en el navegador. Las cifras se leen de `web/resumen.js`,
que se regenera automáticamente al registrar un movimiento (CLI o MCP) o con
`exportar-web`. Este archivo tampoco se versiona porque contiene tus totales.

## Estructura

- `src/gastos_cli/`: modelo y validaciones, almacenamiento JSON con bloqueo, CLI y exportación web.
- `servidor_mcp.py`: herramientas MCP `resumen_financiero`, `registrar_movimiento_financiero`, `estado_proyecto` y `validar_ruta_segura`.
- `.claude/`: reglas, hooks de protección, skills, comandos y subagentes de Claude Code.
- `tests/`: pruebas con `pytest`.
