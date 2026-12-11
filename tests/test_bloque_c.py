import importlib.util
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from gastos_cli.almacenamiento import AlmacenMovimientos

RAIZ = Path(__file__).resolve().parents[1]


# --- Escritura concurrente ----------------------------------------------------

def test_agregar_concurrente_en_hilos_no_pierde_movimientos(tmp_path: Path):
    almacen = AlmacenMovimientos(tmp_path / "movimientos.json")
    total = 25

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda i: almacen.agregar("gasto", f"{i + 1}.00", "ocio", f"m{i}", "2026-12-10"), range(total)))

    movimientos = almacen.cargar()
    assert len(movimientos) == total
    assert sorted(m.id for m in movimientos) == list(range(1, total + 1))
    assert not almacen.ruta_bloqueo.exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_agregar_concurrente_entre_procesos(tmp_path: Path):
    """Simula CLI y servidor MCP escribiendo a la vez desde procesos distintos."""
    archivo = tmp_path / "movimientos.json"
    script = (
        "import sys\n"
        "from gastos_cli.almacenamiento import AlmacenMovimientos\n"
        "a = AlmacenMovimientos(sys.argv[1])\n"
        "for i in range(5):\n"
        "    a.agregar('gasto', '1.00', 'ocio', sys.argv[2], '2026-12-10')\n"
    )
    env = {**os.environ, "PYTHONPATH": str(RAIZ / "src")}
    procesos = [
        subprocess.Popen([sys.executable, "-c", script, str(archivo), f"p{n}"], env=env)
        for n in range(4)
    ]
    assert all(p.wait(timeout=60) == 0 for p in procesos)

    movimientos = AlmacenMovimientos(archivo).cargar()
    assert len(movimientos) == 20
    assert len({m.id for m in movimientos}) == 20


def test_bloqueo_abandonado_se_recupera(tmp_path: Path):
    almacen = AlmacenMovimientos(tmp_path / "movimientos.json")
    almacen.ruta_bloqueo.write_text("99999", encoding="utf-8")
    viejo = time.time() - 120
    os.utime(almacen.ruta_bloqueo, (viejo, viejo))

    almacen.agregar("ingreso", "10", "salario", "", "2026-12-10")
    assert len(almacen.cargar()) == 1


def test_bloqueo_ocupado_agota_espera(tmp_path: Path, monkeypatch):
    import gastos_cli.almacenamiento as mod

    monkeypatch.setattr(mod, "ESPERA_BLOQUEO_S", 0.2)
    almacen = AlmacenMovimientos(tmp_path / "movimientos.json")
    almacen.ruta_bloqueo.write_text("1", encoding="utf-8")  # bloqueo reciente, ajeno

    with pytest.raises(TimeoutError):
        almacen.agregar("ingreso", "10", "salario", "", "2026-12-10")
    assert not (tmp_path / "movimientos.json").exists()


# --- Política de rutas unificada (MCP == hook) --------------------------------

@pytest.fixture(scope="module")
def servidor():
    spec = importlib.util.spec_from_file_location("servidor_mcp", RAIZ / "servidor_mcp.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize(
    "ruta",
    [
        "datos/movimientos.json",
        "web/../datos/movimientos.json",
        str(RAIZ / "web" / ".." / "datos" / "movimientos.json"),
        ".claude/settings.json",
        ".claude/hooks/proteger_web.py",
        ".claude/rules/web.md",
        ".mcp.json",
        ".env",
        "uv.lock",
        "../fuera_del_proyecto.txt",
    ],
)
def test_mcp_validar_ruta_bloquea(servidor, ruta):
    assert servidor.validar_ruta_segura(ruta)["permitida"] is False


@pytest.mark.parametrize("ruta", ["web/index.html", "src/gastos_cli/modelo.py", "tests/test_gastos.py"])
def test_mcp_validar_ruta_permite(servidor, ruta):
    assert servidor.validar_ruta_segura(ruta)["permitida"] is True


@pytest.mark.parametrize(
    "ruta",
    ["datos/movimientos.json", ".claude/hooks/x.py", "web/index.html", "uv.lock", ".claude/skills/a/SKILL.md"],
)
def test_mcp_y_hook_coinciden(servidor, ruta):
    resultado = servidor.validar_ruta_segura(ruta)
    assert resultado["permitida"] == (servidor.politica_rutas.is_protected(ruta) is None)


def test_estado_proyecto_no_expone_ruta_absoluta(servidor):
    estado = servidor.estado_proyecto()
    assert estado["raiz"] == RAIZ.name
    assert all(not Path(p).is_absolute() for p in estado["archivos_claude"] + estado["archivos_web"])


def test_estado_proyecto_omite_caches(servidor):
    # Cargar el hook como módulo genera .claude/hooks/__pycache__: no debe listarse.
    archivos = servidor.estado_proyecto()["archivos_claude"]
    assert ".claude/hooks/proteger_web.py" in archivos
    assert not [a for a in archivos if "__pycache__" in a or a.endswith(".pyc")]


# --- Errores del MCP con motivo legible ---------------------------------------

@pytest.fixture
def servidor_con_tmp(servidor, tmp_path, monkeypatch):
    """Redirige el almacén del servidor a un archivo temporal: no toca datos reales."""
    archivo = tmp_path / "movimientos.json"
    monkeypatch.setattr(servidor, "AlmacenMovimientos", lambda: AlmacenMovimientos(archivo))
    return servidor, archivo


@pytest.mark.parametrize(
    ("monto", "fragmento"),
    [("0.001", "mayor que cero"), ("1e30", "no puede superar"), ("abc", "número válido")],
)
def test_mcp_registrar_devuelve_motivo(servidor_con_tmp, monto, fragmento):
    from mcp.server.mcpserver.exceptions import ToolError

    servidor, archivo = servidor_con_tmp
    with pytest.raises(ToolError, match=fragmento):
        servidor.registrar_movimiento_financiero(tipo="gasto", monto=monto, categoria="ocio")
    assert not archivo.exists()


def test_mcp_registrar_categoria_invalida_devuelve_motivo(servidor_con_tmp):
    from mcp.server.mcpserver.exceptions import ToolError

    servidor, _ = servidor_con_tmp
    with pytest.raises(ToolError, match="Categoría 'inventada' no válida"):
        servidor.registrar_movimiento_financiero(tipo="gasto", monto="5", categoria="inventada")


def test_mcp_resumen_errores_devuelven_motivo(servidor_con_tmp):
    from mcp.server.mcpserver.exceptions import ToolError

    servidor, archivo = servidor_con_tmp
    with pytest.raises(ToolError, match="filtro 'tipo'"):
        servidor.resumen_financiero(tipo="otro")

    archivo.write_text("{corrupto", encoding="utf-8")
    with pytest.raises(ToolError, match="no es JSON válido"):
        servidor.resumen_financiero()


def test_mcp_registrar_valido_sigue_funcionando(servidor_con_tmp):
    servidor, archivo = servidor_con_tmp
    resultado = servidor.registrar_movimiento_financiero(tipo="ingreso", monto="10", categoria="salario", fecha="2026-12-10")
    assert resultado["monto"] == "10.00"
    assert archivo.exists()
