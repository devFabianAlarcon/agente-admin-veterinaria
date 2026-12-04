"""Cuentas de la factura. Siempre en código, nunca las hace el modelo."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def redondear(valor: float) -> float:
    """Redondeo comercial a 2 decimales: 10.465 → 10.47 (round() de Python daría 10.46)."""
    return float(Decimal(str(valor)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def recargo_tarjeta(subtotal: float, tarifa: float) -> float:
    """388 × 0.0299 = 11.6012 → 11.60 · 350 × 0.0299 = 10.465 → 10.47"""
    return redondear(Decimal(str(subtotal)) * Decimal(str(tarifa)))


def dinero(valor: float) -> str:
    return f"${valor:,.2f}"


def cantidad(valor: float) -> str:
    """1 → «1», 1.5 → «1.5»"""
    return f"{valor:g}"
