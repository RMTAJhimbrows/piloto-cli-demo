from pathlib import Path
import pytest

from gastos_cli.almacenamiento import AlmacenMovimientos
from gastos_cli.cli import main as cli_main
from gastos_cli.modelo import Movimiento, calcular_resumen


def test_crear_movimiento_valido():
    mov = Movimiento.crear(
        mov_id=1,
        tipo="gasto",
        monto_raw="45.5",
        categoria="Alimentacion",
        descripcion="Compra semanal",
        fecha="2026-12-10",
    )
    assert mov.tipo == "gasto"
    assert str(mov.monto) == "45.50"
    assert mov.categoria == "alimentacion"
    assert mov.fecha == "2026-12-10"


@pytest.mark.parametrize("monto_invalido", ["0", "-10", "abc", ""])
def test_rechaza_montos_invalidos(monto_invalido: str):
    with pytest.raises(ValueError):
        Movimiento.crear(
            mov_id=1,
            tipo="gasto",
            monto_raw=monto_invalido,
            categoria="ocio",
        )


def test_rechaza_categoria_invalida():
    with pytest.raises(ValueError):
        Movimiento.crear(
            mov_id=1,
            tipo="ingreso",
            monto_raw="100",
            categoria="categoria_inventada",
        )


def test_resumen_y_tasa_ahorro(tmp_path: Path):
    almacen = AlmacenMovimientos(tmp_path / "movimientos.json")
    almacen.agregar("ingreso", "2000.00", "salario", "Nómina", "2026-12-01")
    almacen.agregar("gasto", "600.00", "vivienda", "Alquiler", "2026-12-02")
    almacen.agregar("gasto", "200.00", "alimentacion", "Super", "2026-12-03")

    resumen = calcular_resumen(almacen.cargar())
    assert resumen["ingresos_totales"] == "2000.00"
    assert resumen["gastos_totales"] == "800.00"
    assert resumen["balance_neto"] == "1200.00"
    assert resumen["tasa_ahorro_pct"] == "60.00"
    assert resumen["gastos_por_categoria"] == {
        "vivienda": "600.00",
        "alimentacion": "200.00",
    }


def test_cli_registrar_y_resumen(tmp_path: Path, capsys):
    archivo = tmp_path / "movimientos.json"

    rc1 = cli_main([
        "--archivo", str(archivo),
        "registrar", "ingreso", "1500", "salario", "Pago", "--fecha", "2026-12-01",
    ])
    assert rc1 == 0

    rc2 = cli_main([
        "--archivo", str(archivo),
        "registrar", "gasto", "300", "ocio", "Cine", "--fecha", "2026-12-05",
    ])
    assert rc2 == 0

    rc3 = cli_main(["--archivo", str(archivo), "resumen"])
    assert rc3 == 0
    salida = capsys.readouterr().out
    assert "Balance neto:     1200.00" in salida
    assert "Tasa de ahorro:   80.00%" in salida


def test_cli_error_en_monto_negativo(tmp_path: Path, capsys):
    archivo = tmp_path / "movimientos.json"
    rc = cli_main(["--archivo", str(archivo), "registrar", "gasto", "-5", "ocio"])
    assert rc == 1
    assert "Error:" in capsys.readouterr().err


# --- Bloque B: montos límite --------------------------------------------------

@pytest.mark.parametrize("monto", ["0.001", "0.004", "0.00", "1e30", "1000000000000", "NaN", "Infinity"])
def test_rechaza_montos_limite(monto: str):
    with pytest.raises(ValueError):
        Movimiento.crear(mov_id=1, tipo="gasto", monto_raw=monto, categoria="ocio")


@pytest.mark.parametrize(
    ("monto", "esperado"),
    [("0.005", "0.01"), ("0.01", "0.01"), ("2.675", "2.68"), ("999999999999.99", "999999999999.99")],
)
def test_redondeo_half_up_y_maximo(monto: str, esperado: str):
    mov = Movimiento.crear(mov_id=1, tipo="gasto", monto_raw=monto, categoria="ocio")
    assert f"{mov.monto:.2f}" == esperado


@pytest.mark.parametrize("monto", ["1e30", "0.001"])
def test_cli_monto_fuera_de_rango_no_rompe(tmp_path: Path, capsys, monto: str):
    archivo = tmp_path / "movimientos.json"
    rc = cli_main(["--archivo", str(archivo), "registrar", "gasto", monto, "ocio"])
    assert rc == 1
    assert "Error:" in capsys.readouterr().err
    assert not archivo.exists()


# --- Bloque B: JSON corrupto o incompleto -------------------------------------

@pytest.mark.parametrize(
    ("contenido", "fragmento"),
    [
        ("{no es json", "no es JSON válido"),
        ('{"id": "1"}', "lista JSON"),
        ('["texto"]', "objeto JSON"),
        ('[{"id": "1", "tipo": "gasto", "monto": "5"}]', "faltan campos"),
        ('[{"id": "1", "tipo": "gasto", "monto": "5", "categoria": "ocio", "fecha": ""}]', "fecha"),
        ('[{"id": "x", "tipo": "gasto", "monto": "5", "categoria": "ocio", "fecha": "2026-12-10"}]', "id no válido"),
        ('[{"id": "1", "tipo": "gasto", "monto": "1e30", "categoria": "ocio", "fecha": "2026-12-10"}]', "monto"),
    ],
)
def test_cargar_json_invalido_lanza_value_error(tmp_path: Path, contenido: str, fragmento: str):
    archivo = tmp_path / "movimientos.json"
    archivo.write_text(contenido, encoding="utf-8")
    with pytest.raises(ValueError, match=fragmento):
        AlmacenMovimientos(archivo).cargar()


@pytest.mark.parametrize("comando", ["resumen", "listar"])
def test_cli_json_corrupto_devuelve_error_controlado(tmp_path: Path, capsys, comando: str):
    archivo = tmp_path / "movimientos.json"
    archivo.write_text('[{"id": "1", "tipo": "gasto"}]', encoding="utf-8")
    rc = cli_main(["--archivo", str(archivo), comando])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Error:" in err and "Movimiento #1" in err


def test_cli_archivo_inaccesible_devuelve_error_controlado(tmp_path: Path, capsys):
    # Un directorio en lugar de un archivo provoca un OSError al leer.
    rc = cli_main(["--archivo", str(tmp_path), "resumen"])
    assert rc == 1
    assert "Error" in capsys.readouterr().err