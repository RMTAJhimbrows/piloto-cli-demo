import json
from pathlib import Path

import pytest

import gastos_cli.web as web
from gastos_cli.almacenamiento import AlmacenMovimientos
from gastos_cli.cli import main as cli_main
from gastos_cli.modelo import Movimiento

RAIZ = Path(__file__).resolve().parents[1]


# --- Fecha estricta YYYY-MM-DD -------------------------------------------------

@pytest.mark.parametrize("fecha", ["20261210", "2026-W50-4", "2026-12-1", "10/12/2026", "2026-12-10T10:00", "２０２６-12-10"])
def test_rechaza_formatos_de_fecha_no_estrictos(fecha):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        Movimiento.crear(1, "gasto", "5", "ocio", fecha=fecha)


def test_rechaza_fecha_inexistente():
    with pytest.raises(ValueError, match="no existe"):
        Movimiento.crear(1, "gasto", "5", "ocio", fecha="2026-02-30")


def test_acepta_fecha_estricta_con_espacios():
    assert Movimiento.crear(1, "gasto", "5", "ocio", fecha=" 2026-12-10 ").fecha == "2026-12-10"


# --- id numérico ---------------------------------------------------------------

def test_id_se_guarda_como_numero(tmp_path: Path):
    archivo = tmp_path / "movimientos.json"
    AlmacenMovimientos(archivo).agregar("gasto", "5", "ocio", "", "2026-12-10")
    assert json.loads(archivo.read_text(encoding="utf-8"))[0]["id"] == 1


def test_carga_id_en_formato_antiguo_texto(tmp_path: Path):
    archivo = tmp_path / "movimientos.json"
    archivo.write_text(
        '[{"id": "7", "tipo": "gasto", "monto": "5.00", "categoria": "ocio", "fecha": "2026-12-10"}]',
        encoding="utf-8",
    )
    almacen = AlmacenMovimientos(archivo)
    assert almacen.cargar()[0].id == 7
    assert almacen.agregar("gasto", "1", "ocio", "", "2026-12-10").id == 8


# --- Panel web generado ----------------------------------------------------------

def _leer_resumen_js(ruta: Path) -> dict:
    texto = ruta.read_text(encoding="utf-8")
    cuerpo = texto.split("window.RESUMEN_FINANCIERO = ", 1)[1].rstrip().rstrip(";")
    return json.loads(cuerpo)


def test_exportar_web_genera_js_valido(tmp_path: Path):
    archivo = tmp_path / "movimientos.json"
    salida = tmp_path / "resumen.js"
    AlmacenMovimientos(archivo).agregar("ingreso", "100", "salario", "", "2026-12-10")

    rc = cli_main(["--archivo", str(archivo), "exportar-web", "--salida", str(salida)])
    assert rc == 0
    datos = _leer_resumen_js(salida)
    assert datos["ingresos_totales"] == "100.00"
    assert datos["balance_neto"] == "100.00"
    assert "generado_en" in datos


def test_registrar_actualiza_panel_solo_con_almacen_real(tmp_path: Path, monkeypatch):
    """Con --archivo alternativo (como en pruebas) no se toca web/resumen.js."""
    llamado = []
    monkeypatch.setattr(web, "exportar_resumen_web", lambda *a, **k: llamado.append(a))
    rc = cli_main(["--archivo", str(tmp_path / "m.json"), "registrar", "gasto", "5", "ocio"])
    assert rc == 0
    assert llamado == []


def test_registrar_actualiza_panel_con_almacen_por_defecto(tmp_path: Path, monkeypatch):
    import gastos_cli.almacenamiento as alm

    archivo = tmp_path / "movimientos.json"
    salida = tmp_path / "resumen.js"
    # Simula que el almacén temporal es el del proyecto y redirige la salida web.
    monkeypatch.setattr(alm, "RUTA_POR_DEFECTO", archivo)
    monkeypatch.setattr(web, "RUTA_POR_DEFECTO", archivo)
    monkeypatch.setattr(web, "RUTA_WEB_POR_DEFECTO", salida)

    almacen = AlmacenMovimientos(archivo)
    almacen.agregar("gasto", "12.5", "ocio", "", "2026-12-10")
    assert web.actualizar_panel_web(almacen) == salida
    assert _leer_resumen_js(salida)["gastos_totales"] == "12.50"


def test_panel_web_no_rompe_si_datos_corruptos(tmp_path: Path, capsys):
    archivo = tmp_path / "movimientos.json"
    archivo.write_text("{corrupto", encoding="utf-8")
    assert web.actualizar_panel_web(AlmacenMovimientos(archivo), salida=tmp_path / "r.js") is None
    assert "Aviso" in capsys.readouterr().err


def test_index_html_no_tiene_cifras_escritas_a_mano():
    import re

    html = (RAIZ / "web" / "index.html").read_text(encoding="utf-8")
    # Ninguna tarjeta de métricas lleva un importe fijo: todas empiezan con "—".
    valores = re.findall(r'class="card-value"[^>]*>([^<]*)<', html)
    assert len(valores) == 4 and all(v.strip() == "—" for v in valores)
    assert '<script src="resumen.js"></script>' in html


# --- Datos de ejemplo versionados ---------------------------------------------

def test_datos_de_ejemplo_son_validos():
    movimientos = AlmacenMovimientos(RAIZ / "datos" / "movimientos.ejemplo.json").cargar()
    assert len(movimientos) == 4
    assert [m.id for m in movimientos] == [1, 2, 3, 4]


# --- CLI: descripción que empieza por '-' -------------------------------------

def test_cli_descripcion_con_guion_usando_separador(tmp_path: Path):
    archivo = tmp_path / "movimientos.json"
    rc = cli_main(["--archivo", str(archivo), "registrar", "gasto", "5", "ocio", "--", "-descuento"])
    assert rc == 0
    assert AlmacenMovimientos(archivo).cargar()[0].descripcion == "-descuento"
