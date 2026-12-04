"""Datos del dominio. Todo lo que el agente ve sale de aquí, nunca de la imaginación del modelo."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Dueno:
    id: int
    nombre: str
    apellido: str
    email: str
    telefono: str = ""
    qbo_customer_id: str = ""

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombre} {self.apellido}"


@dataclass(frozen=True)
class Mascota:
    id: int
    nombre: str
    especie: str
    dueno: Dueno
    alias: tuple[str, ...] = ()
    hermanos: int = 1  # cuántas mascotas tiene el dueño (incluida esta)

    @property
    def nombre_completo(self) -> str:
        """«Toby Gómez»: el nombre que va en el memo de la factura y en la carpeta."""
        return f"{self.nombre} {self.dueno.apellido}"


@dataclass(frozen=True)
class Producto:
    id: str
    nombre: str
    precio: float
    tipo: str = "Service"  # Service | NonInventory

    @property
    def es_recargo_tarjeta(self) -> bool:
        return "transaction fee" in self.nombre.lower()


@dataclass(frozen=True)
class Linea:
    producto_id: str
    nombre: str
    cantidad: float
    precio: float

    @property
    def importe(self) -> float:
        from .dinero import redondear

        return redondear(self.cantidad * self.precio)


@dataclass(frozen=True)
class Factura:
    id: str
    numero: str
    cliente_id: str
    fecha: str  # AAAA-MM-DD
    memo: str
    lineas: tuple[Linea, ...]
    total: float
    saldo: float
    email: str = ""

    @property
    def pagada(self) -> bool:
        return self.saldo <= 0.004


@dataclass(frozen=True)
class Correo:
    id: int
    de: str
    asunto: str
    cuerpo: str
    recibido: str
    estado: str = "nuevo"  # nuevo | urgente | respondido | descartado


@dataclass(frozen=True)
class Documento:
    mascota_id: int
    tipo: str  # informe_medico | factura
    fecha: str
    ruta: str  # la ruta que ve la persona: «Toby Gómez/Medical Notes/Toby Gómez | Medical Notes | TrueBalance | 2026-11-20.pdf»
    archivo: str = ""  # la clave en Storage (solo caracteres seguros)


@dataclass
class Adjunto:
    nombre: str
    contenido: bytes
    tipo_mime: str = "application/pdf"


@dataclass
class CorreoSaliente:
    para: str
    asunto: str
    cuerpo: str
    adjuntos: list[Adjunto] = field(default_factory=list)
