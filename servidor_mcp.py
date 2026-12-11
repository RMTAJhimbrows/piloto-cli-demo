from contextlib import contextmanager
import importlib.util
import os
from pathlib import Path
import sys
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from gastos_cli.almacenamiento import AlmacenMovimientos  # noqa: E402
from gastos_cli.modelo import calcular_resumen  # noqa: E402
from gastos_cli.web import actualizar_panel_web  # noqa: E402

mcp = MCPServer("piloto-tools")


def _cargar_politica_rutas():
    """Carga la política de rutas del hook PreToolUse: una única fuente de verdad."""
    hook = PROJECT_ROOT / ".claude" / "hooks" / "proteger_web.py"
    spec = importlib.util.spec_from_file_location("proteger_web", hook)
    if spec is None or spec.loader is None:
        raise ImportError(f"No se pudo cargar la política de rutas desde {hook}")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


# El hook resuelve las rutas relativas respecto a CLAUDE_PROJECT_DIR.
os.environ["CLAUDE_PROJECT_DIR"] = str(PROJECT_ROOT)
politica_rutas = _cargar_politica_rutas()


CACHES_IGNORADAS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}


def _listar_archivos(directorio: Path) -> list[str]:
    """Archivos del directorio (rutas relativas POSIX), sin cachés ni bytecode."""
    if not directorio.exists():
        return []
    return sorted(
        p.relative_to(PROJECT_ROOT).as_posix()
        for p in directorio.rglob("*")
        if p.is_file()
        and not CACHES_IGNORADAS.intersection(p.relative_to(PROJECT_ROOT).parts)
        and p.suffix not in {".pyc", ".pyo"}
    )


@contextmanager
def _errores_para_cliente():
    """Convierte los errores esperados en ToolError para que el cliente vea el motivo.

    El SDK oculta el texto de cualquier otra excepción ("Error executing tool ...").
    """
    try:
        yield
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    except OSError as exc:  # incluye TimeoutError del bloqueo de movimientos.json
        raise ToolError(f"Error de acceso al archivo de movimientos: {exc}") from exc


@mcp.tool()
def estado_proyecto() -> dict:
    """Devuelve un resumen rápido de la estructura de .claude/ y web/."""
    claude_dir = PROJECT_ROOT / ".claude"
    web_dir = PROJECT_ROOT / "web"

    claude_items = _listar_archivos(claude_dir)
    web_items = _listar_archivos(web_dir)

    return {
        # Solo el nombre del proyecto: no se expone la ruta absoluta local.
        "raiz": PROJECT_ROOT.name,
        "archivos_claude": claude_items,
        "archivos_web": web_items,
        "total_web": len(web_items),
    }


@mcp.tool()
def validar_ruta_segura(ruta_relativa: str) -> dict:
    """Comprueba si una ruta del proyecto es segura para edición.

    Aplica exactamente la misma política que el hook PreToolUse (proteger_web.py)
    y, además, rechaza rutas que salen del proyecto.
    """
    path = Path(ruta_relativa)
    resuelta = (path if path.is_absolute() else PROJECT_ROOT / path).resolve()

    if not resuelta.is_relative_to(PROJECT_ROOT):
        motivo = "La ruta está fuera del proyecto."
    else:
        motivo = politica_rutas.is_protected(ruta_relativa)

    return {
        "ruta": ruta_relativa,
        "permitida": motivo is None,
        "motivo": motivo or "Ruta válida.",
    }


@mcp.tool()
def resumen_financiero(tipo: str | None = None) -> dict:
    """Devuelve el resumen de ingresos, gastos, balance neto y tasa de ahorro."""
    with _errores_para_cliente():
        almacen = AlmacenMovimientos()
        movimientos = almacen.cargar()
        if tipo is not None:
            tipo_limpio = tipo.strip().lower()
            if tipo_limpio not in ("ingreso", "gasto"):
                raise ValueError("El filtro 'tipo' debe ser 'ingreso' o 'gasto'.")
            movimientos = [m for m in movimientos if m.tipo == tipo_limpio]
        return calcular_resumen(movimientos)


@mcp.tool()
def registrar_movimiento_financiero(
    tipo: str,
    monto: str | float | int,
    categoria: str,
    descripcion: str = "",
    fecha: str | None = None,
) -> dict:
    """Registra un ingreso o gasto validado en datos/movimientos.json."""
    with _errores_para_cliente():
        almacen = AlmacenMovimientos()
        mov = almacen.agregar(
            tipo=tipo,
            monto_raw=monto,
            categoria=categoria,
            descripcion=descripcion,
            fecha=fecha,
        )
    actualizar_panel_web(almacen)
    return mov.to_dict()


if __name__ == "__main__":
    mcp.run(transport="stdio")