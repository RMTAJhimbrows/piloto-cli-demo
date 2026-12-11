import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
HOOK = RAIZ / ".claude" / "hooks" / "proteger_web.py"

_spec = importlib.util.spec_from_file_location("proteger_web", HOOK)
proteger_web = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(proteger_web)


@pytest.fixture(autouse=True)
def proyecto(monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(RAIZ))


@pytest.mark.parametrize(
    "ruta",
    [
        "datos/movimientos.json",
        str(RAIZ / "datos" / "movimientos.json"),
        str(RAIZ / "web" / ".." / "datos" / "movimientos.json"),  # absoluta con '..'
        "web/../datos/movimientos.json",
        ".claude/settings.json",
        str(RAIZ / "web" / ".." / ".claude" / "settings.local.json"),
        ".claude/hooks/proteger_web.py",
        ".claude/rules/finanzas.md",
        ".mcp.json",
        ".env",
        "uv.lock",
    ],
)
def test_rutas_protegidas(ruta):
    assert proteger_web.is_protected(ruta) is not None


@pytest.mark.parametrize(
    "ruta",
    ["web/index.html", "src/gastos_cli/modelo.py", "tests/test_gastos.py", ".claude/skills/x/SKILL.md"],
)
def test_rutas_permitidas(ruta):
    assert proteger_web.is_protected(ruta) is None


@pytest.mark.parametrize(
    "comando",
    [
        "echo [] > datos/movimientos.json",
        "rm datos/movimientos.json",
        "uv run python -c \"open('datos/movimientos.json','w').write('[]')\"",
        "sed -i 's/a/b/' .claude/hooks/proteger_web.py",
        "Set-Content .claude\\settings.json '{}'",
        "cp /tmp/x .mcp.json",
    ],
)
def test_comandos_bloqueados(comando):
    assert proteger_web.check_shell_command(comando) is not None


@pytest.mark.parametrize(
    "comando",
    [
        "uv run pytest",
        "uv run python -m gastos_cli.cli registrar gasto 10 alimentacion",
        "cat datos/movimientos.json",
        "uv run pytest 2>&1",
        "ls -la .claude/rules/",
    ],
)
def test_comandos_permitidos(comando):
    assert proteger_web.check_shell_command(comando) is None


@pytest.mark.parametrize(
    "payload",
    [
        {"tool_name": "Write", "tool_input": {"file_path": "datos/movimientos.json"}},
        {"tool_name": "MultiEdit", "tool_input": {"file_path": ".claude/rules/web.md"}},
        {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": ".claude/hooks/x.ipynb"}},
        {"tool_name": "Bash", "tool_input": {"command": "echo [] > datos/movimientos.json"}},
        {"tool_name": "PowerShell", "tool_input": {"command": "Remove-Item datos\\movimientos.json"}},
    ],
)
def test_payload_bloqueado(payload):
    assert proteger_web.check_payload(payload) is not None


def _ejecutar(stdin: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin,
        capture_output=True,
        text=True,
        env={**__import__("os").environ, "CLAUDE_PROJECT_DIR": str(RAIZ)},
    )


def test_main_bloquea_con_codigo_2():
    r = _ejecutar(json.dumps({"tool_name": "Write", "tool_input": {"file_path": "datos/movimientos.json"}}))
    assert r.returncode == 2
    assert "movimientos.json" in r.stderr


def test_main_permite_ruta_normal():
    r = _ejecutar(json.dumps({"tool_name": "Write", "tool_input": {"file_path": "web/index.html"}}))
    assert r.returncode == 0


def test_main_falla_en_cerrado_con_json_invalido():
    r = _ejecutar("esto no es json")
    assert r.returncode == 2
