"""Exporta el resumen financiero para el panel estático de web/.

Se genera un archivo JavaScript (no JSON) para que web/index.html pueda
cargarlo con <script src> incluso abierto con file://, sin servidor.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from gastos_cli.almacenamiento import RUTA_POR_DEFECTO, AlmacenMovimientos
from gastos_cli.modelo import calcular_resumen

RUTA_WEB_POR_DEFECTO = Path(__file__).resolve().parents[2] / "web" / "resumen.js"


def exportar_resumen_web(resumen: dict, salida: Path = RUTA_WEB_POR_DEFECTO) -> Path:
    """Escribe `window.RESUMEN_FINANCIERO = {...};` de forma atómica."""
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    datos = {**resumen, "generado_en": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    contenido = (
        "// Archivo generado por gastos-cli: no editar a mano.\n"
        "// Se regenera al registrar movimientos o con `gastos-cli exportar-web`.\n"
        f"window.RESUMEN_FINANCIERO = {json.dumps(datos, indent=2, ensure_ascii=True)};\n"
    )
    fd, tmp = tempfile.mkstemp(dir=salida.parent, prefix=f".{salida.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(contenido)
        os.replace(tmp, salida)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return salida


def actualizar_panel_web(almacen: AlmacenMovimientos, salida: Path | None = None) -> Path | None:
    """Regenera el panel tras un cambio de datos.

    Sin `salida` explícita solo actúa sobre el almacén real del proyecto, para
    que pruebas o archivos alternativos (--archivo) no sobrescriban el panel.
    Un fallo aquí no debe deshacer el registro ya guardado: se avisa y sigue.
    """
    if salida is None:
        if almacen.ruta_archivo.resolve() != RUTA_POR_DEFECTO.resolve():
            return None
        salida = RUTA_WEB_POR_DEFECTO
    try:
        return exportar_resumen_web(calcular_resumen(almacen.cargar()), salida)
    except (OSError, ValueError) as exc:
        print(f"Aviso: no se pudo actualizar el panel web: {exc}", file=sys.stderr)
        return None
