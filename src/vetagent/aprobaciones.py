"""La regla más importante del proyecto, en código: nada que escriba o envíe se ejecuta sin que una persona lo apruebe.

Las herramientas del agente solo PROPONEN (dejan una Accion pendiente). El bot muestra cada propuesta con
botones ✅ / ❌ y la ejecución la hace este módulo al aprobar, una sola vez, sin pasar por el modelo.
"""
from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable


class ErrorNegocio(Exception):
    """Algo que el agente debe explicar o corregir (mascota ambigua, producto que no existe, factura de otro cliente…)."""


@dataclass
class Accion:
    id: str
    chat_id: int
    tipo: str  # factura | pago | envio | respuesta | documento
    resumen: str
    datos: dict
    clave: str = ""  # una propuesta nueva con la misma clave reemplaza a la anterior (la Dra. pidió un cambio)
    estado: str = "pendiente"  # pendiente | ejecutando | hecha | fallo | rechazada | reemplazada
    resultado: str = ""
    mostrada: bool = False
    creada: datetime = field(default_factory=datetime.now)


class Cola:
    def __init__(self, ejecutores: dict[str, Callable[[dict], str]]) -> None:
        self._ejecutores = ejecutores
        self._acciones: dict[str, Accion] = {}
        self._candado = threading.Lock()

    def proponer(self, chat_id: int, tipo: str, resumen: str, datos: dict, clave: str = "") -> Accion:
        if tipo not in self._ejecutores:
            raise ValueError(f"tipo de acción desconocido: {tipo}")
        with self._candado:
            if clave:
                for vieja in self._acciones.values():
                    if vieja.chat_id == chat_id and vieja.clave == clave and vieja.estado == "pendiente":
                        vieja.estado = "reemplazada"
            accion = Accion(secrets.token_hex(3), chat_id, tipo, resumen, datos, clave)
            self._acciones[accion.id] = accion
            return accion

    def sin_mostrar(self, chat_id: int) -> list[Accion]:
        """Las propuestas que el bot todavía no le mostró a la persona (las marca como mostradas)."""
        with self._candado:
            nuevas = [a for a in self._acciones.values() if a.chat_id == chat_id and a.estado == "pendiente" and not a.mostrada]
            for a in nuevas:
                a.mostrada = True
            return nuevas

    def pendientes(self, chat_id: int, tipo: str | None = None) -> list[Accion]:
        return [a for a in self._acciones.values()
                if a.chat_id == chat_id and a.estado == "pendiente" and (tipo is None or a.tipo == tipo)]

    def todas(self, chat_id: int) -> list[Accion]:
        return [a for a in self._acciones.values() if a.chat_id == chat_id]

    def obtener(self, accion_id: str) -> Accion | None:
        return self._acciones.get(accion_id)

    def aprobar(self, accion_id: str, chat_id: int) -> Accion:
        """Ejecuta la acción. Un segundo clic (o un clic de otro chat) no hace nada."""
        with self._candado:
            accion = self._acciones.get(accion_id)
            if accion is None or accion.chat_id != chat_id:
                raise ErrorNegocio("Esa propuesta no existe.")
            if accion.estado != "pendiente":
                raise ErrorNegocio(f"Esa propuesta ya está {accion.estado}.")
            accion.estado = "ejecutando"
        try:
            accion.resultado = self._ejecutores[accion.tipo](accion.datos)
            accion.estado = "hecha"
        except Exception as e:  # noqa: BLE001 — cualquier falla se le muestra a la persona, no se reintenta sola
            accion.resultado = str(e)
            accion.estado = "fallo"
        return accion

    def rechazar(self, accion_id: str, chat_id: int) -> Accion:
        with self._candado:
            accion = self._acciones.get(accion_id)
            if accion is None or accion.chat_id != chat_id:
                raise ErrorNegocio("Esa propuesta no existe.")
            if accion.estado != "pendiente":
                raise ErrorNegocio(f"Esa propuesta ya está {accion.estado}.")
            accion.estado = "rechazada"
            return accion
