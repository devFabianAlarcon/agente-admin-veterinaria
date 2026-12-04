"""Las herramientas que el modelo puede usar.

- Las de CONSULTA traen datos reales (mascotas, facturas, precios, documentos, correos).
- Las de PROPUESTA no ejecutan nada: dejan una acción pendiente que la persona aprueba con un botón.
- marcar_urgente es la única que actúa sola: no le escribe a nadie, solo avisa a la Dra.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Callable

from langchain.tools import ToolRuntime, tool
from pydantic import BaseModel, Field

from .aprobaciones import Cola, ErrorNegocio
from .dinero import cantidad, dinero
from .modelos import Factura, Mascota
from .servicios import ItemPedido, Servicios


@dataclass(frozen=True)
class Contexto:
    """Quién está hablando con el agente: llega a cada herramienta, el modelo no lo ve ni lo puede cambiar."""

    chat_id: int


class Item(BaseModel):
    producto: str = Field(description="Nombre del producto o tratamiento como lo dijo la Dra., p. ej. «acupuntura extra»")
    cantidad: float = Field(1, description="Cantidad; 1 si no la dijo")
    precio: float | None = Field(None, description="SOLO si la Dra. dijo el precio explícitamente. Si no, déjalo vacío: el sistema lo busca")


def _seguro(funcion: Callable) -> Callable:
    """Un error de negocio vuelve al modelo como texto para que lo explique o pregunte; no rompe la conversación."""

    @functools.wraps(funcion)
    def envoltura(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        except ErrorNegocio as e:
            return f"ERROR: {e}"

    return envoltura


def _mascota(m: Mascota) -> str:
    return (f"id={m.id} · {m.nombre_completo} ({m.especie}) · dueño: {m.dueno.nombre_completo} <{m.dueno.email}>"
            + (f" · el dueño tiene {m.hermanos} mascotas" if m.hermanos > 1 else ""))


def _factura(f: Factura) -> str:
    lineas = "; ".join(f"{l.nombre} × {cantidad(l.cantidad)} a {dinero(l.precio)}" for l in f.lineas)
    estado = "PAGADA" if f.pagada else f"PENDIENTE, saldo {dinero(f.saldo)}"
    return f"id={f.id} · #{f.numero} · {f.fecha} · memo «{f.memo}» · {lineas} · total {dinero(f.total)} · {estado}"


class Herramientas:
    def __init__(self, servicios: Servicios, cola: Cola, lector_pdf: Callable[[bytes], str] | None = None) -> None:
        self.s, self.cola, self.lector_pdf = servicios, cola, lector_pdf
        self.avisos: dict[int, list[str]] = {}

    def lista(self) -> list:
        s, cola = self.s, self.cola

        @tool
        @_seguro
        def buscar_mascota(nombre: str) -> str:
            """Busca una mascota por su nombre (y apellido del dueño si lo hay). Úsala SIEMPRE antes de cualquier otra acción.
            Si devuelve varias, pregunta de cuál dueño es; nunca elijas tú."""
            encontradas = s.buscar_mascotas(nombre)
            if not encontradas:
                return f"No hay ninguna mascota que se llame «{nombre}». Pregunta el nombre completo o el del dueño."
            cabeza = "VARIAS — pregunta cuál:\n" if len(encontradas) > 1 else ""
            return cabeza + "\n".join(_mascota(m) for m in encontradas)

        @tool
        @_seguro
        def historial_facturas(mascota_id: int, cuantas: int = 3) -> str:
            """Las últimas facturas de la mascota, de la más reciente a la más antigua, con productos, precios y si están pagadas."""
            facturas = s.facturas_de_mascota(s.mascota(mascota_id))[: max(1, min(cuantas, 10))]
            return "\n".join(_factura(f) for f in facturas) or "Sin facturas."

        @tool
        @_seguro
        def facturas_pendientes(mascota_id: int) -> str:
            """Las facturas sin pagar de la mascota."""
            pendientes = s.pendientes(s.mascota(mascota_id))
            return "\n".join(_factura(f) for f in pendientes) or "No tiene facturas pendientes."

        @tool
        @_seguro
        def facturas_del_mes(mascota_id: int, anio: int, mes: int) -> str:
            """Las facturas de la mascota en un mes (p. ej. octubre de 2026 → anio=2026, mes=10)."""
            facturas = s.facturas_del_mes(s.mascota(mascota_id), anio, mes)
            return "\n".join(_factura(f) for f in facturas) or "No hay facturas en ese mes."

        @tool
        @_seguro
        def buscar_producto(texto: str) -> str:
            """Busca productos o tratamientos en la lista de precios."""
            productos = s.buscar_productos(texto)
            return "\n".join(f"{p.nombre} · lista {dinero(p.precio)}" for p in productos) or f"No hay nada parecido a «{texto}»."

        @tool
        @_seguro
        def documentos_de_mascota(mascota_id: int) -> str:
            """Los documentos guardados en la carpeta de la mascota (informes médicos y facturas)."""
            docs = s.docs.de_mascota(s.mascota(mascota_id).id)
            return "\n".join(f"{d.tipo} · {d.fecha} · {d.ruta}" for d in sorted(docs, key=lambda d: d.fecha)) or "La carpeta está vacía."

        @tool
        @_seguro
        def correos_nuevos() -> str:
            """Los correos de clientes que nadie ha atendido."""
            correos = s.buzon.nuevos()
            return "\n\n".join(f"correo_id={c.id} · de {c.de} · {c.recibido} · «{c.asunto}»\n{c.cuerpo}" for c in correos) or "No hay correos nuevos."

        @tool
        @_seguro
        def mascotas_del_cliente(email: str) -> str:
            """Las mascotas del dueño con ese correo. Úsala para saber de quién es un correo."""
            return "\n".join(_mascota(m) for m in s.mascotas_del_email(email)) or f"No hay ningún cliente con el correo {email}."

        @tool
        @_seguro
        def leer_pdf_recibido(archivo_id: str) -> str:
            """Lee un PDF que llegó por el chat: devuelve paciente, fecha de la consulta y tipo de documento si los encuentra."""
            if archivo_id not in s.archivos:
                return "ERROR: no tengo ese archivo."
            if self.lector_pdf is None:
                return "No puedo leer el PDF: pregunta de qué mascota es y la fecha de la consulta."
            return self.lector_pdf(s.archivos[archivo_id].contenido)

        @tool
        @_seguro
        def proponer_factura(mascota_id: int, usar_ultima_factura: bool, runtime: ToolRuntime[Contexto], agregar: list[Item] | None = None,
                             quitar: list[str] | None = None, pago_con_tarjeta: bool = False, fecha: str | None = None) -> str:
            """Prepara una factura NUEVA para aprobar (no la crea). usar_ultima_factura=True copia los productos y precios de la última;
            agregar/quitar la ajustan. Los precios los pone el sistema (último cobrado o lista); pasa precio solo si la Dra. lo dijo.
            pago_con_tarjeta=True suma el recargo. fecha AAAA-MM-DD; vacía = hoy. Una propuesta nueva para la misma mascota reemplaza la anterior."""
            borrador = s.borrador_factura(mascota_id, usar_ultima_factura,
                                          [ItemPedido(i.producto, i.cantidad, i.precio) for i in (agregar or [])], quitar or [], pago_con_tarjeta, fecha)
            accion = cola.proponer(runtime.context.chat_id, "factura", borrador.resumen(), s.datos_factura(borrador), clave=f"factura:{mascota_id}")
            return f"Propuesta {accion.id} lista para aprobar:\n{borrador.resumen()}"

        @tool
        @_seguro
        def proponer_pago(mascota_id: int, metodo: str, runtime: ToolRuntime[Contexto], factura_id: str | None = None) -> str:
            """Prepara el registro de un pago para aprobar (no lo registra). metodo: transferencia, tarjeta, efectivo, cheque o zelle.
            Sin factura_id usa la única pendiente; si hay varias devuelve la lista para preguntar."""
            resumen, datos = s.preparar_pago(mascota_id, metodo, factura_id)
            accion = cola.proponer(runtime.context.chat_id, "pago", resumen, datos, clave=f"pago:{datos['factura_id']}")
            return f"Propuesta {accion.id} lista para aprobar:\n{resumen}\n(factura_id={datos['factura_id']})"

        @tool
        @_seguro
        def proponer_envio_documentos(factura_id: str, runtime: ToolRuntime[Contexto]) -> str:
            """Prepara el correo al dueño con la factura PAGADA y el informe médico de esa consulta (no lo envía).
            Se puede proponer junto con el pago, en el mismo turno. Avisa si falta el informe."""
            pago_pendiente = any(a.datos.get("factura_id") == str(factura_id) for a in cola.pendientes(runtime.context.chat_id, "pago"))
            resumen, datos = s.preparar_envio(str(factura_id), pago_pendiente)
            accion = cola.proponer(runtime.context.chat_id, "envio", resumen, datos, clave=f"envio:{factura_id}")
            return f"Propuesta {accion.id} lista para aprobar:\n{resumen}"

        @tool
        @_seguro
        def proponer_respuesta_correo(correo_id: int, texto: str, runtime: ToolRuntime[Contexto], factura_id: str | None = None) -> str:
            """Prepara la respuesta a un correo de cliente para aprobar (no la envía). factura_id adjunta el PDF de esa factura,
            que debe ser del mismo cliente. Nunca para temas médicos: esos van con marcar_urgente."""
            resumen, datos = s.preparar_respuesta(correo_id, texto, factura_id)
            accion = cola.proponer(runtime.context.chat_id, "respuesta", resumen, datos, clave=f"respuesta:{correo_id}")
            return f"Propuesta {accion.id} lista para aprobar:\n{resumen}"

        @tool
        @_seguro
        def marcar_urgente(correo_id: int, motivo: str, runtime: ToolRuntime[Contexto]) -> str:
            """Marca un correo como urgente y avisa a la Dra. Úsala para TODO tema médico (síntomas, medicamentos, dosis, emergencias).
            No responde al cliente."""
            aviso = s.marcar_urgente(correo_id, motivo)
            self.avisos.setdefault(runtime.context.chat_id, []).append(aviso)
            return aviso

        @tool
        @_seguro
        def proponer_guardar_documento(mascota_id: int, archivo_id: str, tipo: str, fecha: str, runtime: ToolRuntime[Contexto]) -> str:
            """Prepara el guardado de un PDF recibido en la carpeta de la mascota (no lo guarda). tipo: informe_medico o factura.
            fecha: la de la CONSULTA, AAAA-MM-DD."""
            resumen, datos = s.preparar_guardado(mascota_id, archivo_id, tipo, fecha)
            accion = cola.proponer(runtime.context.chat_id, "documento", resumen, datos, clave=f"documento:{archivo_id}")
            return f"Propuesta {accion.id} lista para aprobar:\n{resumen}"

        return [buscar_mascota, historial_facturas, facturas_pendientes, facturas_del_mes, buscar_producto, documentos_de_mascota,
                correos_nuevos, mascotas_del_cliente, leer_pdf_recibido, proponer_factura, proponer_pago, proponer_envio_documentos,
                proponer_respuesta_correo, marcar_urgente, proponer_guardar_documento]

    def avisos_de(self, chat_id: int) -> list[str]:
        return self.avisos.pop(chat_id, [])
