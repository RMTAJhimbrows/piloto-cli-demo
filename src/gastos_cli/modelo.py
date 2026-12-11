from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Literal

TipoMovimiento = Literal["ingreso", "gasto"]

_FECHA_ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)

CATEGORIAS_VALIDAS = {
    "salario",
    "freelance",
    "vivienda",
    "alimentacion",
    "transporte",
    "ocio",
    "suscripciones",
    "ahorro",
    "otros",
}


# Tope por movimiento: mantiene los importes muy por debajo de la precisión
# del contexto Decimal (28 dígitos) y evita InvalidOperation al redondear.
MONTO_MAXIMO = Decimal("999999999999.99")


def redondear_dinero(valor: Decimal) -> Decimal:
    return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parsear_monto(monto_raw: str | int | float | Decimal) -> Decimal:
    try:
        monto = Decimal(str(monto_raw).strip())
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise ValueError("El monto debe ser un número válido.") from exc

    if not monto.is_finite():
        raise ValueError("El monto debe ser un número válido.")
    if monto > MONTO_MAXIMO:
        raise ValueError(f"El monto no puede superar {MONTO_MAXIMO}.")

    redondeado = redondear_dinero(monto)
    # Se valida tras redondear: '0.001' se guardaría como 0.00.
    if redondeado <= Decimal("0"):
        raise ValueError("El monto debe ser mayor que cero (mínimo 0.01).")

    return redondeado


def normalizar_categoria(categoria: str) -> str:
    limpia = categoria.strip().lower()
    if not limpia:
        raise ValueError("La categoría no puede estar vacía.")
    if limpia not in CATEGORIAS_VALIDAS:
        permitidas = ", ".join(sorted(CATEGORIAS_VALIDAS))
        raise ValueError(f"Categoría '{limpia}' no válida. Usa una de: {permitidas}.")
    return limpia


def normalizar_fecha(fecha_str: str | None) -> str:
    if fecha_str is None or not fecha_str.strip():
        return date.today().isoformat()
    limpia = fecha_str.strip()
    # date.fromisoformat (3.11+) también acepta '20261210' o '2026-W50-4':
    # se exige exactamente YYYY-MM-DD antes de validar que la fecha exista.
    if not _FECHA_ISO_RE.fullmatch(limpia):
        raise ValueError("La fecha debe tener el formato YYYY-MM-DD.")
    try:
        return date.fromisoformat(limpia).isoformat()
    except ValueError as exc:
        raise ValueError(f"La fecha '{limpia}' no existe.") from exc


@dataclass(frozen=True)
class Movimiento:
    id: int
    tipo: TipoMovimiento
    monto: Decimal
    categoria: str
    descripcion: str
    fecha: str

    @classmethod
    def crear(
        cls,
        mov_id: int,
        tipo: str,
        monto_raw: str | int | float | Decimal,
        categoria: str,
        descripcion: str = "",
        fecha: str | None = None,
    ) -> Movimiento:
        tipo_limpio = tipo.strip().lower()
        if tipo_limpio not in ("ingreso", "gasto"):
            raise ValueError("El tipo debe ser 'ingreso' o 'gasto'.")

        monto = parsear_monto(monto_raw)
        cat = normalizar_categoria(categoria)
        desc = descripcion.strip()
        fecha_iso = normalizar_fecha(fecha)

        return cls(
            id=mov_id,
            tipo=tipo_limpio,  # type: ignore[arg-type]
            monto=monto,
            categoria=cat,
            descripcion=desc,
            fecha=fecha_iso,
        )

    def to_dict(self) -> dict[str, int | str]:
        # id como número; from_dict sigue aceptando el formato antiguo ("1").
        return {
            "id": self.id,
            "tipo": self.tipo,
            "monto": f"{self.monto:.2f}",
            "categoria": self.categoria,
            "descripcion": self.descripcion,
            "fecha": self.fecha,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Movimiento:
        """Reconstruye un movimiento guardado; cualquier dato inválido lanza ValueError."""
        if not isinstance(data, dict):
            raise ValueError("cada movimiento debe ser un objeto JSON.")

        faltan = [c for c in ("id", "tipo", "monto", "categoria", "fecha") if c not in data]
        if faltan:
            raise ValueError(f"faltan campos obligatorios: {', '.join(faltan)}.")

        fecha = data["fecha"]
        if not isinstance(fecha, str) or not fecha.strip():
            # Al cargar no se inventa la fecha de hoy: un registro sin fecha es un error.
            raise ValueError("la fecha guardada está vacía.")

        try:
            mov_id = int(data["id"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"id no válido: {data['id']!r}.") from exc

        return cls.crear(
            mov_id=mov_id,
            tipo=str(data["tipo"]),
            monto_raw=data["monto"],
            categoria=str(data["categoria"]),
            descripcion=str(data.get("descripcion") or ""),
            fecha=fecha,
        )


def calcular_resumen(movimientos: list[Movimiento]) -> dict:
    ingresos = Decimal("0.00")
    gastos = Decimal("0.00")
    gastos_por_categoria: dict[str, Decimal] = {}

    for mov in movimientos:
        if mov.tipo == "ingreso":
            ingresos += mov.monto
        elif mov.tipo == "gasto":
            gastos += mov.monto
            gastos_por_categoria[mov.categoria] = (
                gastos_por_categoria.get(mov.categoria, Decimal("0.00")) + mov.monto
            )

    ingresos = redondear_dinero(ingresos)
    gastos = redondear_dinero(gastos)
    balance_neto = redondear_dinero(ingresos - gastos)

    tasa_ahorro_pct = (
        redondear_dinero((balance_neto / ingresos) * Decimal("100"))
        if ingresos > Decimal("0")
        else Decimal("0.00")
    )

    categorias_ordenadas = {
        k: f"{redondear_dinero(v):.2f}"
        for k, v in sorted(
            gastos_por_categoria.items(),
            key=lambda item: item[1],
            reverse=True,
        )
    }

    return {
        "total_movimientos": len(movimientos),
        "ingresos_totales": f"{ingresos:.2f}",
        "gastos_totales": f"{gastos:.2f}",
        "balance_neto": f"{balance_neto:.2f}",
        "tasa_ahorro_pct": f"{tasa_ahorro_pct:.2f}",
        "gastos_por_categoria": categorias_ordenadas,
    }