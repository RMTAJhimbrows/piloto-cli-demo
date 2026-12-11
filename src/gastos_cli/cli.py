from __future__ import annotations

import argparse
import sys
from pathlib import Path

from gastos_cli.almacenamiento import AlmacenMovimientos, RUTA_POR_DEFECTO
from gastos_cli.modelo import calcular_resumen
from gastos_cli.web import RUTA_WEB_POR_DEFECTO, actualizar_panel_web


def _configurar_salida_utf8() -> None:
    # En Windows, con la salida redirigida, Python usa la página de códigos local
    # y las tildes o el guion largo se ven mal: se fuerza UTF-8.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gastos-cli",
        description="Gestor sencillo de ingresos, gastos y ahorro personal.",
    )
    parser.add_argument(
        "--archivo",
        type=Path,
        default=RUTA_POR_DEFECTO,
        help="Ruta al archivo JSON de movimientos.",
    )

    subparsers = parser.add_subparsers(dest="comando", required=True)

    p_reg = subparsers.add_parser("registrar", help="Registra un ingreso o gasto.")
    p_reg.add_argument("tipo", choices=["ingreso", "gasto"], help="Tipo de movimiento.")
    p_reg.add_argument("monto", help="Monto mayor que 0 (ej. 45.50).")
    p_reg.add_argument("categoria", help="Categoría válida (ej. salario, alimentacion).")
    p_reg.add_argument(
        "descripcion",
        nargs="?",
        default="",
        help="Descripción opcional. Si empieza por '-', pon '--' antes: registrar gasto 5 ocio -- \"-texto\".",
    )
    p_reg.add_argument("--fecha", default=None, help="Fecha ISO YYYY-MM-DD (por defecto hoy).")

    p_res = subparsers.add_parser("resumen", help="Muestra balance y ahorro.")
    p_res.add_argument("--tipo", choices=["ingreso", "gasto"], default=None, help="Filtra por tipo.")

    p_list = subparsers.add_parser("listar", help="Lista movimientos registrados.")
    p_list.add_argument("--tipo", choices=["ingreso", "gasto"], default=None, help="Filtra por tipo.")
    p_list.add_argument("--categoria", default=None, help="Filtra por categoría.")

    p_web = subparsers.add_parser("exportar-web", help="Regenera web/resumen.js para el panel.")
    p_web.add_argument(
        "--salida", type=Path, default=RUTA_WEB_POR_DEFECTO, help="Archivo JS de salida."
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    _configurar_salida_utf8()
    parser = construir_parser()
    args = parser.parse_args(argv)
    almacen = AlmacenMovimientos(args.archivo)

    try:
        if args.comando == "registrar":
            mov = almacen.agregar(
                tipo=args.tipo,
                monto_raw=args.monto,
                categoria=args.categoria,
                descripcion=args.descripcion,
                fecha=args.fecha,
            )
            print(
                f"[{mov.id}] {mov.fecha} | {mov.tipo.upper()} | "
                f"{mov.categoria}: {mov.monto:.2f}"
                + (f" ({mov.descripcion})" if mov.descripcion else "")
            )
            actualizar_panel_web(almacen)
            return 0

        if args.comando == "exportar-web":
            salida = actualizar_panel_web(almacen, salida=args.salida)
            if salida is None:
                return 1
            print(f"Panel web actualizado: {salida.name}")
            return 0

        if args.comando == "resumen":
            movimientos = almacen.cargar()
            if args.tipo:
                movimientos = [m for m in movimientos if m.tipo == args.tipo]
            resumen = calcular_resumen(movimientos)
            print(f"Movimientos:      {resumen['total_movimientos']}")
            print(f"Ingresos totales: {resumen['ingresos_totales']}")
            print(f"Gastos totales:   {resumen['gastos_totales']}")
            print(f"Balance neto:     {resumen['balance_neto']}")
            print(f"Tasa de ahorro:   {resumen['tasa_ahorro_pct']}%")
            if resumen["gastos_por_categoria"]:
                print("Gastos por categoría:")
                for cat, total in resumen["gastos_por_categoria"].items():
                    print(f"  - {cat}: {total}")
            return 0

        if args.comando == "listar":
            movimientos = almacen.cargar()
            if args.tipo:
                movimientos = [m for m in movimientos if m.tipo == args.tipo]
            if args.categoria:
                cat_filtro = args.categoria.strip().lower()
                movimientos = [m for m in movimientos if m.categoria == cat_filtro]
            if not movimientos:
                print("No hay movimientos que coincidan con el filtro.")
                return 0
            for m in movimientos:
                desc = f" — {m.descripcion}" if m.descripcion else ""
                print(f"#{m.id} | {m.fecha} | {m.tipo:<7} | {m.categoria:<13} | {m.monto:>8.2f}{desc}")
            return 0

    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error de acceso al archivo de movimientos: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())