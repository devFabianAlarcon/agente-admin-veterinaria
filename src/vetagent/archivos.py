"""Nombre y carpeta de cada documento, con el mismo formato que usa el portal."""
from __future__ import annotations

from .modelos import Mascota

CARPETA = {"informe_medico": "Medical Notes", "factura": "Invoices"}
DOCUMENTO = {"informe_medico": "Medical Notes", "factura": "Invoice"}


def nombre_documento(mascota: Mascota, tipo: str, fecha: str, empresa: str) -> str:
    """«Toby Gómez | Medical Notes | TrueBalance | 2026-11-20.pdf»"""
    return f"{mascota.nombre_completo} | {DOCUMENTO[tipo]} | {empresa} | {fecha}.pdf"


def ruta_documento(mascota: Mascota, tipo: str, nombre: str) -> str:
    return f"{mascota.nombre_completo}/{CARPETA[tipo]}/{nombre}"


def clave_storage(mascota: Mascota, tipo: str, fecha: str, sufijo: str = "") -> str:
    """Supabase Storage no acepta «|» ni tildes en la clave: «mascota-1/informe_medico/2026-11-20.pdf»."""
    return f"mascota-{mascota.id}/{tipo}/{fecha}{sufijo}.pdf"
