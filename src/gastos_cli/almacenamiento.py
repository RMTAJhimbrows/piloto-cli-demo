from __future__ import annotations

import json
import os
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from gastos_cli.modelo import Movimiento

RUTA_POR_DEFECTO = Path(__file__).resolve().parents[2] / "datos" / "movimientos.json"

# Segundos máximos esperando el bloqueo, y antigüedad a partir de la cual un
# bloqueo se considera abandonado (p. ej. un proceso que murió a mitad).
ESPERA_BLOQUEO_S = 10.0
BLOQUEO_ABANDONADO_S = 30.0


class AlmacenMovimientos:
    def __init__(self, ruta_archivo: Path = RUTA_POR_DEFECTO) -> None:
        self.ruta_archivo = Path(ruta_archivo)

    @property
    def ruta_bloqueo(self) -> Path:
        return self.ruta_archivo.with_name(self.ruta_archivo.name + ".lock")

    @contextmanager
    def _bloqueo(self) -> Iterator[None]:
        """Bloqueo entre procesos (CLI y servidor MCP) mediante un archivo .lock exclusivo."""
        self.ruta_archivo.parent.mkdir(parents=True, exist_ok=True)
        lock = self.ruta_bloqueo
        limite = time.monotonic() + ESPERA_BLOQUEO_S
        while True:
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except FileExistsError:
                try:
                    if time.time() - lock.stat().st_mtime > BLOQUEO_ABANDONADO_S:
                        lock.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() > limite:
                    raise TimeoutError(
                        f"No se pudo bloquear '{self.ruta_archivo.name}': otro proceso lo está usando."
                    ) from None
                time.sleep(0.02)
        try:
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            yield
        finally:
            lock.unlink(missing_ok=True)

    def cargar(self) -> list[Movimiento]:
        if not self.ruta_archivo.exists():
            return []
        contenido = self.ruta_archivo.read_text(encoding="utf-8").strip()
        if not contenido:
            return []
        try:
            raw = json.loads(contenido)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"El archivo de movimientos '{self.ruta_archivo.name}' no es JSON válido "
                f"(línea {exc.lineno}, columna {exc.colno})."
            ) from exc
        if not isinstance(raw, list):
            raise ValueError("El archivo de movimientos debe contener una lista JSON.")

        movimientos = []
        for posicion, item in enumerate(raw, start=1):
            try:
                movimientos.append(Movimiento.from_dict(item))
            except ValueError as exc:
                raise ValueError(f"Movimiento #{posicion} del archivo no válido: {exc}") from exc
        return movimientos

    def guardar(self, movimientos: list[Movimiento]) -> None:
        """Escritura atómica con un temporal de nombre único en el mismo directorio."""
        self.ruta_archivo.parent.mkdir(parents=True, exist_ok=True)
        datos = [m.to_dict() for m in movimientos]
        fd, tmp_nombre = tempfile.mkstemp(
            dir=self.ruta_archivo.parent, prefix=f".{self.ruta_archivo.name}.", suffix=".tmp"
        )
        tmp_path = Path(tmp_nombre)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(datos, indent=2, ensure_ascii=False) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            self._reemplazar(tmp_path)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise

    def _reemplazar(self, tmp_path: Path) -> None:
        # En Windows os.replace falla si otro proceso tiene el destino abierto
        # justo en ese instante (p. ej. leyendo): se reintenta brevemente.
        for intento in range(50):
            try:
                os.replace(tmp_path, self.ruta_archivo)
                return
            except PermissionError:
                if intento == 49:
                    raise
                time.sleep(0.02)

    def agregar(
        self,
        tipo: str,
        monto_raw: str | int | float,
        categoria: str,
        descripcion: str = "",
        fecha: str | None = None,
    ) -> Movimiento:
        # Leer-modificar-escribir dentro del bloqueo: dos procesos a la vez no
        # pueden perder movimientos ni repetir id.
        with self._bloqueo():
            actuales = self.cargar()
            siguiente_id = max((m.id for m in actuales), default=0) + 1
            nuevo = Movimiento.crear(
                mov_id=siguiente_id,
                tipo=tipo,
                monto_raw=monto_raw,
                categoria=categoria,
                descripcion=descripcion,
                fecha=fecha,
            )
            actuales.append(nuevo)
            self.guardar(actuales)
        return nuevo