"""Hook PreToolUse: bloquea escrituras en rutas protegidas del proyecto.

Cubre herramientas de edición (Edit, Write, MultiEdit, NotebookEdit) y
comandos de shell (Bash, PowerShell). Sale con código 2 y el motivo en
stderr para que Claude Code cancele la acción.
"""

import json
import os
import re
import sys
from pathlib import Path

PROTECTED_EXACT = {".env", ".env.local", ".env.production", "uv.lock", ".mcp.json"}
PROTECTED_PARTS = {"secrets", ".git"}
PROTECTED_CLAUDE_DIRS = {"hooks", "rules"}

SHELL_TOOLS = {"Bash", "PowerShell"}

# Fragmentos de ruta protegidos que se buscan dentro de un comando de shell.
SHELL_PROTECTED_RE = re.compile(
    r"movimientos\.json|\.claude[\\/]+(?:hooks|rules|settings[^\s\"';|&]*\.json)"
    r"|\.mcp\.json|uv\.lock|(?:^|[\s\"'\\/])\.env\b",
    re.IGNORECASE,
)

# Indicios de que el comando escribe, mueve o borra archivos.
SHELL_WRITE_RE = re.compile(
    r"(?<![0-9&])>(?!&)"  # redirección > o >> (no 2>&1)
    r"|\b(?:rm|del|erase|mv|move|cp|copy|tee|truncate|touch|chmod|ln|dd|install)\b"
    r"|\bsed\b[^|;&]*\s-i"
    r"|\b(?:Set|Add|Clear)-Content\b|\bOut-File\b|\b(?:Remove|Move|Copy|New|Rename)-Item\b"
    r"|\bpython[0-9.]*(?:\.exe)?\s+(?:-\w+\s+)*-c\b"
    r"|\.write(?:_text|_bytes)?\s*\(|\bopen\s*\(",
    re.IGNORECASE,
)


def _configure_stdio_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")).resolve()


def is_protected(file_path_str: str) -> str | None:
    """Devuelve el motivo si la ruta está protegida; None si se permite."""
    if not file_path_str:
        return None

    project_dir = _project_dir()
    raw_path = Path(file_path_str)
    # Resolver siempre (también rutas absolutas) para neutralizar '..' y enlaces.
    resolved_path = (raw_path if raw_path.is_absolute() else project_dir / raw_path).resolve()

    parts_lower = {p.lower() for p in raw_path.parts} | {p.lower() for p in resolved_path.parts}
    name_lower = resolved_path.name.lower()

    if name_lower in PROTECTED_EXACT or name_lower.startswith(".env."):
        return f"No se permite modificar '{file_path_str}' por política de seguridad."

    if parts_lower & PROTECTED_PARTS:
        return f"No se permite modificar rutas dentro de '{file_path_str}'."

    movimientos_path = (project_dir / "datos" / "movimientos.json").resolve()
    if resolved_path == movimientos_path:
        return (
            "No se permite editar 'datos/movimientos.json' directamente. "
            "Usa 'uv run python -m gastos_cli.cli registrar ...' o el MCP 'registrar_movimiento_financiero'."
        )

    claude_dir = (project_dir / ".claude").resolve()
    if resolved_path.parent == claude_dir and name_lower.startswith("settings") and name_lower.endswith(".json"):
        return f"No se permite modificar '{file_path_str}' desde hooks/ediciones automáticas."

    try:
        relative_to_claude = resolved_path.relative_to(claude_dir)
    except ValueError:
        relative_to_claude = None
    if relative_to_claude and relative_to_claude.parts and relative_to_claude.parts[0].lower() in PROTECTED_CLAUDE_DIRS:
        return f"No se permite modificar '{file_path_str}': los hooks y reglas de .claude/ solo se editan a mano."

    return None


def check_shell_command(command: str) -> str | None:
    """Bloquea comandos de shell que escriben sobre rutas protegidas (heurístico)."""
    if not command:
        return None
    if SHELL_PROTECTED_RE.search(command) and SHELL_WRITE_RE.search(command):
        return (
            "Comando bloqueado: parece modificar una ruta protegida "
            "(movimientos.json, .claude/hooks, .claude/rules, settings, .mcp.json, .env o uv.lock). "
            "Usa la CLI o el MCP para los datos, o pide al usuario que edite la configuración a mano."
        )
    return None


def check_payload(payload: dict) -> str | None:
    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}

    if tool_name in SHELL_TOOLS:
        return check_shell_command(tool_input.get("command", ""))

    for key in ("file_path", "notebook_path", "path"):
        reason = is_protected(tool_input.get(key, ""))
        if reason:
            return reason
    return None


def main() -> int:
    _configure_stdio_utf8()

    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("payload no es un objeto JSON")
    except (json.JSONDecodeError, ValueError) as exc:
        # Fallar en cerrado: si no se puede analizar la entrada, no se permite la acción.
        print(f"proteger_web: entrada de hook inválida ({exc}); acción bloqueada.", file=sys.stderr)
        return 2

    reason = check_payload(payload)
    if reason:
        print(reason, file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
