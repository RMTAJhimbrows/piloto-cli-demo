import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2])).resolve()
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _formatear_ruta(ruta: Path, base: Path) -> str:
    try:
        return ruta.relative_to(base).as_posix()
    except ValueError:
        return ruta.as_posix()


def _obtener_resumen_opcional(base: Path) -> dict | None:
    archivo_movimientos = base / "datos" / "movimientos.json"
    if not archivo_movimientos.exists():
        return None
    try:
        from gastos_cli.almacenamiento import AlmacenMovimientos
        from gastos_cli.modelo import calcular_resumen

        movimientos = AlmacenMovimientos(archivo_movimientos).cargar()
        return calcular_resumen(movimientos)
    except Exception as exc:
        print(f"regenerar_web: no se pudo calcular el resumen ({exc}).", file=sys.stderr)
        return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0

    tool_input = payload.get("tool_input") or {}
    file_path_str = tool_input.get("file_path", "")
    if not file_path_str:
        return 0

    raw_edited = Path(file_path_str)
    edited_path = (raw_edited if raw_edited.is_absolute() else (PROJECT_ROOT / raw_edited)).resolve()

    web_dir = (PROJECT_ROOT / "web").resolve()
    if web_dir not in edited_path.parents and edited_path != web_dir:
        return 0

    web_files = []
    if web_dir.exists():
        web_files = sorted(
            p.relative_to(PROJECT_ROOT).as_posix()
            for p in web_dir.rglob("*")
            if p.is_file()
        )

    manifest_path = PROJECT_ROOT / ".claude" / "web-manifest.json"
    manifest_data: dict = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "last_edited": _formatear_ruta(edited_path, PROJECT_ROOT),
        "web_files": web_files,
    }

    resumen = _obtener_resumen_opcional(PROJECT_ROOT)
    if resumen is not None:
        manifest_data["resumen_financiero"] = resumen

    # Escritura atómica: un temporal y luego reemplazo, para no dejar el manifest a medias.
    tmp_path = manifest_path.with_name(manifest_path.name + ".tmp")
    tmp_path.write_text(
        json.dumps(manifest_data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_path, manifest_path)
    print(f"Manifest actualizado en {manifest_path.name} ({len(web_files)} archivos en web/).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())