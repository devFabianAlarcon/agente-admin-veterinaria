"""Las reglas del negocio. Las herramientas del agente llaman a esto; el modelo nunca calcula ni inventa datos."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from .aprobaciones import ErrorNegocio
from .archivos import nombre_documento
from .dinero import cantidad, dinero, recargo_tarjeta, redondear
from .modelos import Adjunto, Correo, CorreoSaliente, Documento, Factura, Linea, Mascota, Producto
from .nombres import coincidencia, normalizar
from .puertos import Buzon, Cartero, Contabilidad, Documentos, Mascotas

METODOS_PAGO = ("transferencia", "tarjeta", "efectivo", "cheque", "zelle")

# Palabras que convierten un correo en tema médico: lo responde la veterinaria, nunca el agente.
_MEDICO = re.compile(
    r"\b(vomit\w*|diarrea\w*|medicament\w*|medicina\w*|dosis|pastilla\w*|antibiotic\w*|sangr\w*|convulsi\w*|"
    r"fiebre|cojea\w*|dolor\w*|herid\w*|envenen\w*|toxic\w*|intoxic\w*|no come|no quiere comer|emergencia\w*|"
    r"urgencia\w*|respira\w*|desmay\w*|sintoma\w*)\b"
)


def es_tema_medico(texto: str) -> bool:
    return bool(_MEDICO.search(normalizar(texto)))


@dataclass(frozen=True)
class ItemPedido:
    producto: str
    cantidad: float = 1
    precio: float | None = None  # solo si la persona DIJO el precio


@dataclass
class Borrador:
    mascota: Mascota
    fecha: str
    lineas: list[tuple[Linea, str]]  # (línea, de dónde salió el precio)
    subtotal: float
    recargo: float
    total: float
    advertencias: list[str] = field(default_factory=list)

    def resumen(self) -> str:
        filas = [f"🧾 Factura para {self.mascota.nombre_completo} ({self.mascota.dueno.nombre_completo}) · {self.fecha}"]
        for linea, origen in self.lineas:
            filas.append(f"• {linea.nombre} × {cantidad(linea.cantidad)} = {dinero(linea.importe)}  ({origen})")
        if self.recargo:
            filas.append(f"Subtotal {dinero(self.subtotal)} · recargo tarjeta {dinero(self.recargo)}")
        filas.append(f"Total: {dinero(self.total)}")
        filas += [f"⚠️ {a}" for a in self.advertencias]
        return "\n".join(filas)


@dataclass
class ArchivoRecibido:
    nombre: str
    contenido: bytes


class Servicios:
    def __init__(self, mascotas: Mascotas, conta: Contabilidad, docs: Documentos, buzon: Buzon, cartero: Cartero,
                 empresa: str = "TrueBalance", tarifa_tarjeta: float = 0.0299, hoy: Callable[[], date] = date.today) -> None:
        self.mascotas, self.conta, self.docs, self.buzon, self.cartero = mascotas, conta, docs, buzon, cartero
        self.empresa, self.tarifa, self.hoy = empresa, tarifa_tarjeta, hoy
        self.archivos: dict[str, ArchivoRecibido] = {}  # PDFs que llegaron por el chat, esperando a que se guarden

    # ── Mascotas ──────────────────────────────────────────────────────
    def buscar_mascotas(self, texto: str) -> list[Mascota]:
        """Las que mejor coinciden. Un nombre exacto gana a uno parecido («Luna» no trae a «Lunita»)."""
        mejor, encontradas = 0, []
        for m in self.mascotas.todas():
            nivel = max(coincidencia(texto, n) for n in (m.nombre, m.nombre_completo, *m.alias))
            if nivel > mejor:
                mejor, encontradas = nivel, [m]
            elif nivel == mejor and nivel > 0:
                encontradas.append(m)
        return encontradas

    def mascota(self, mascota_id: int) -> Mascota:
        m = self.mascotas.obtener(int(mascota_id))
        if m is None:
            raise ErrorNegocio(f"No hay ninguna mascota con id {mascota_id}. Búscala primero con buscar_mascota.")
        return m

    def mascotas_del_email(self, email: str) -> list[Mascota]:
        return [m for m in self.mascotas.todas() if m.dueno.email.lower() == email.strip().lower()]

    # ── Facturas ──────────────────────────────────────────────────────
    def facturas_de_mascota(self, m: Mascota) -> list[Factura]:
        """Las del dueño; si tiene varias mascotas, solo las que nombran a esta en el memo. De la más nueva a la más vieja."""
        facturas = self.conta.facturas_de_cliente(m.dueno.qbo_customer_id)
        if m.hermanos > 1:
            facturas = [f for f in facturas if self._memo_nombra(f.memo, m)]
        return sorted(facturas, key=lambda f: (f.fecha, f.numero), reverse=True)

    @staticmethod
    def _memo_nombra(memo: str, m: Mascota) -> bool:
        partes = re.split(r",|/|\n|\by\b|&", memo)
        return any(coincidencia(p, m.nombre_completo) == 2 or normalizar(p) == normalizar(m.nombre) for p in partes if p.strip())

    def mascota_de_factura(self, f: Factura) -> Mascota | None:
        del_cliente = [m for m in self.mascotas.todas() if m.dueno.qbo_customer_id == f.cliente_id]
        if len(del_cliente) == 1:
            return del_cliente[0]
        nombradas = [m for m in del_cliente if self._memo_nombra(f.memo, m)]
        return nombradas[0] if len(nombradas) == 1 else None

    def factura(self, factura_id: str) -> Factura:
        f = self.conta.factura(str(factura_id))
        if f is None:
            raise ErrorNegocio(f"No existe la factura {factura_id}.")
        return f

    def facturas_del_mes(self, m: Mascota, anio: int, mes: int) -> list[Factura]:
        prefijo = f"{int(anio):04d}-{int(mes):02d}"
        return [f for f in self.facturas_de_mascota(m) if f.fecha.startswith(prefijo)]

    def pendientes(self, m: Mascota) -> list[Factura]:
        return [f for f in self.facturas_de_mascota(m) if not f.pagada]

    # ── Productos y precios ───────────────────────────────────────────
    def buscar_productos(self, texto: str) -> list[Producto]:
        palabras = [p for p in normalizar(texto).split() if len(p) >= 3]
        if not palabras:
            return []
        resultado = []
        for p in self.conta.productos():
            if p.es_recargo_tarjeta:
                continue
            nombre = normalizar(p.nombre)
            if all(any(w.startswith(q[:5]) or coincidencia(q, w) for w in nombre.split()) for q in palabras):
                resultado.append(p)
        # «acupuntura» debe preferir «Acupuntura (60 min)» sobre «Acupuntura extra (30 min)»: gana el nombre más corto
        return sorted(resultado, key=lambda p: len(p.nombre))

    def _producto(self, texto: str) -> Producto:
        encontrados = self.buscar_productos(texto)
        if not encontrados:
            raise ErrorNegocio(f"No encontré «{texto}» en la lista de precios. Pregúntale a la Dra. cuál es.")
        exactos = [p for p in encontrados if normalizar(p.nombre) == normalizar(texto)]
        if exactos:
            return exactos[0]
        mas_corto = [p for p in encontrados if len(p.nombre) == len(encontrados[0].nombre)]
        if len(mas_corto) > 1:
            raise ErrorNegocio(f"«{texto}» puede ser: " + "; ".join(p.nombre for p in mas_corto) + ". Pregunta cuál.")
        return encontrados[0]

    def _recargo(self) -> Producto:
        for p in self.conta.productos():
            if p.es_recargo_tarjeta:
                return p
        raise ErrorNegocio("No existe el producto de recargo de tarjeta en la contabilidad.")

    def _precio(self, m: Mascota, p: Producto, historial: list[Factura]) -> tuple[float, str]:
        for f in historial:
            for linea in f.lineas:
                if linea.producto_id == p.id:
                    return linea.precio, f"último cobrado, {f.fecha}"
        if p.precio <= 0:
            raise ErrorNegocio(f"«{p.nombre}» no tiene precio en la lista ni se le ha cobrado antes a {m.nombre}. Pregunta el precio.")
        return p.precio, "lista de precios"

    def borrador_factura(self, mascota_id: int, usar_ultima: bool, agregar: list[ItemPedido], quitar: list[str],
                         tarjeta: bool, fecha: str | None = None) -> Borrador:
        m = self.mascota(mascota_id)
        fecha = fecha or self.hoy().isoformat()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
            raise ErrorNegocio("La fecha va como AAAA-MM-DD.")
        historial = self.facturas_de_mascota(m)
        lineas: list[tuple[Linea, str]] = []
        if usar_ultima:
            if not historial:
                raise ErrorNegocio(f"{m.nombre_completo} no tiene facturas anteriores. Pregunta qué se le hizo.")
            ultima = historial[0]
            lineas = [(l, f"igual que la factura {ultima.numero} del {ultima.fecha}") for l in ultima.lineas if "transaction fee" not in l.nombre.lower()]
        for texto in quitar:
            antes = len(lineas)
            lineas = [(l, o) for l, o in lineas if not coincidencia(texto, l.nombre) and not self._producto_es(texto, l)]
            if len(lineas) == antes:
                raise ErrorNegocio(f"La factura no tiene «{texto}» para quitar.")
        for item in agregar:
            p = self._producto(item.producto)
            if item.precio is not None:
                precio, origen = float(item.precio), "precio que dijo la Dra."
            else:
                precio, origen = self._precio(m, p, historial)
            if item.cantidad <= 0:
                raise ErrorNegocio("La cantidad debe ser mayor que cero.")
            lineas.append((Linea(p.id, p.nombre, float(item.cantidad), precio), origen))
        if not lineas:
            raise ErrorNegocio("La factura quedaría vacía.")
        subtotal = redondear(sum(l.importe for l, _ in lineas))
        recargo = 0.0
        if tarjeta:
            recargo = recargo_tarjeta(subtotal, self.tarifa)
            fee = self._recargo()
            lineas.append((Linea(fee.id, fee.nombre, 1, recargo), f"{self.tarifa * 100:g} % del subtotal"))
        advertencias = [f"Ya hay una factura de {m.nombre} con fecha {f.fecha} (#{f.numero}, {dinero(f.total)}). ¿Es otra?"
                        for f in historial if f.fecha == fecha]
        return Borrador(m, fecha, lineas, subtotal, recargo, redondear(subtotal + recargo), advertencias)

    def _producto_es(self, texto: str, linea: Linea) -> bool:
        return any(p.id == linea.producto_id for p in self.buscar_productos(texto))

    @staticmethod
    def datos_factura(b: Borrador) -> dict:
        return {"mascota_id": b.mascota.id, "fecha": b.fecha, "memo": b.mascota.nombre_completo, "total": b.total,
                "lineas": [{"producto_id": l.producto_id, "nombre": l.nombre, "cantidad": l.cantidad, "precio": l.precio} for l, _ in b.lineas]}

    def ejecutar_factura(self, datos: dict) -> str:
        m = self.mascota(datos["mascota_id"])
        lineas = [Linea(**l) for l in datos["lineas"]]
        # Idempotencia: si ya existe una igual (mismo día, mascota y total), no se crea otra
        for f in self.conta.facturas_de_cliente(m.dueno.qbo_customer_id):
            if f.fecha == datos["fecha"] and f.memo == datos["memo"] and abs(f.total - datos["total"]) < 0.005:
                return f"Ya existía la factura #{f.numero} igual; no creé otra."
        f = self.conta.crear_factura(m.dueno.qbo_customer_id, datos["fecha"], datos["memo"], lineas)
        return f"Factura #{f.numero} creada para {m.nombre_completo}: {dinero(f.total)}."

    # ── Pagos ─────────────────────────────────────────────────────────
    def preparar_pago(self, mascota_id: int, metodo: str, factura_id: str | None = None) -> tuple[str, dict]:
        m = self.mascota(mascota_id)
        metodo = normalizar(metodo)
        if metodo not in METODOS_PAGO:
            raise ErrorNegocio(f"Método de pago desconocido. Opciones: {', '.join(METODOS_PAGO)}.")
        pendientes = self.pendientes(m)
        if factura_id:
            f = self.factura(factura_id)
            if f not in pendientes:
                raise ErrorNegocio(f"La factura {factura_id} no es una factura pendiente de {m.nombre_completo}.")
        elif not pendientes:
            raise ErrorNegocio(f"{m.nombre_completo} no tiene facturas pendientes.")
        elif len(pendientes) > 1:
            lista = "; ".join(f"#{f.numero} del {f.fecha} por {dinero(f.saldo)} (id {f.id})" for f in pendientes)
            raise ErrorNegocio(f"{m.nombre_completo} tiene varias pendientes: {lista}. Pregunta cuál pagó.")
        else:
            f = pendientes[0]
        resumen = f"💵 Registrar pago de {m.nombre_completo}: factura #{f.numero} del {f.fecha} por {dinero(f.saldo)} ({metodo})"
        if metodo == "tarjeta" and not any("transaction fee" in l.nombre.lower() for l in f.lineas):
            resumen += "\n⚠️ La factura no tiene recargo de tarjeta."
        return resumen, {"factura_id": f.id, "monto": f.saldo, "metodo": metodo, "mascota_id": m.id}

    def ejecutar_pago(self, datos: dict) -> str:
        f = self.factura(datos["factura_id"])
        if f.pagada:
            return f"La factura #{f.numero} ya estaba pagada; no registré nada."
        if abs(f.saldo - datos["monto"]) > 0.005:
            raise ErrorNegocio(f"El saldo cambió ({dinero(f.saldo)}); vuelve a pedir el pago.")
        self.conta.registrar_pago(f, f.saldo, f"Pago por {datos['metodo']} (registrado por el asistente)")
        return f"Pago de {dinero(datos['monto'])} registrado en la factura #{f.numero}."

    # ── Documentos al cliente ─────────────────────────────────────────
    def informe_de(self, m: Mascota, fecha: str) -> Documento | None:
        for d in self.docs.de_mascota(m.id):
            if d.tipo == "informe_medico" and d.fecha == fecha:
                return d
        return None

    def preparar_envio(self, factura_id: str, pago_pendiente: bool) -> tuple[str, dict]:
        f = self.factura(factura_id)
        m = self.mascota_de_factura(f)
        if m is None:
            raise ErrorNegocio(f"No sé de qué mascota es la factura #{f.numero} (memo «{f.memo}»).")
        if not f.pagada and not pago_pendiente:
            raise ErrorNegocio(f"La factura #{f.numero} no está pagada. Primero el pago.")
        informe = self.informe_de(m, f.fecha)
        resumen = (f"📧 Enviar a {m.dueno.nombre_completo} <{m.dueno.email}>: factura pagada #{f.numero}"
                   + (f" + informe médico del {f.fecha}" if informe else ""))
        if informe is None:
            resumen += f"\n⚠️ Falta el informe médico de {m.nombre} del {f.fecha}: se enviaría solo la factura."
        if not f.pagada:
            resumen += "\n(Se envía después de aprobar el pago.)"
        return resumen, {"factura_id": f.id, "mascota_id": m.id}

    def ejecutar_envio(self, datos: dict) -> str:
        f = self.factura(datos["factura_id"])
        m = self.mascota(datos["mascota_id"])
        if not f.pagada:
            raise ErrorNegocio("La factura todavía no está pagada: aprueba primero el pago.")
        pdf = self.conta.pdf_factura(f.id)
        adjuntos = [Adjunto(nombre_documento(m, "factura", f.fecha, self.empresa), pdf)]
        self._archivar_factura(m, f, pdf)
        informe = self.informe_de(m, f.fecha)
        if informe:
            adjuntos.append(Adjunto(nombre_documento(m, "informe_medico", f.fecha, self.empresa), self.docs.leer(informe)))
        cuerpo = (f"Hola {m.dueno.nombre},\n\nAdjuntamos la factura pagada de {m.nombre}"
                  + (" y el informe médico de la consulta" if informe else "") + f" del {f.fecha}.\n\nGracias,\n{self.empresa}")
        estado = self.cartero.enviar(CorreoSaliente(m.dueno.email, f"{m.nombre} · factura y documentos del {f.fecha}", cuerpo, adjuntos))
        return f"Correo a {m.dueno.email} con {len(adjuntos)} adjunto(s): {estado}."

    def _archivar_factura(self, m: Mascota, f: Factura, pdf: bytes) -> None:
        """Como el portal: la factura pagada queda en la carpeta de la mascota (una sola vez)."""
        if any(d.tipo == "factura" and d.fecha == f.fecha for d in self.docs.de_mascota(m.id)):
            return
        try:
            self.docs.guardar(m, "factura", f.fecha, nombre_documento(m, "factura", f.fecha, self.empresa), pdf)
        except FileExistsError:
            pass

    # ── Correos de clientes ───────────────────────────────────────────
    def correo(self, correo_id: int) -> Correo:
        c = self.buzon.obtener(int(correo_id))
        if c is None:
            raise ErrorNegocio(f"No existe el correo {correo_id}.")
        return c

    def marcar_urgente(self, correo_id: int, motivo: str) -> str:
        c = self.correo(correo_id)
        self.buzon.marcar(c.id, "urgente")
        return f"🚨 Correo urgente de {c.de} («{c.asunto}»): {motivo}. Lo debe responder la Dra."

    def preparar_respuesta(self, correo_id: int, texto: str, factura_id: str | None) -> tuple[str, dict]:
        c = self.correo(correo_id)
        if es_tema_medico(c.cuerpo) or es_tema_medico(texto):
            raise ErrorNegocio("Es un tema médico: el asistente no responde. Usa marcar_urgente para avisarle a la Dra.")
        suyas = self.mascotas_del_email(c.de)
        if factura_id:
            f = self.factura(factura_id)
            if not suyas or f.cliente_id != suyas[0].dueno.qbo_customer_id:
                raise ErrorNegocio(f"La factura {factura_id} no es de {c.de}. Nunca se adjuntan documentos de otro cliente.")
        resumen = f"✉️ Responder a {c.de} («{c.asunto}»):\n{texto}" + (f"\n📎 Factura {self.factura(factura_id).numero}" if factura_id else "")
        return resumen, {"correo_id": c.id, "texto": texto, "factura_id": factura_id}

    def ejecutar_respuesta(self, datos: dict) -> str:
        c = self.correo(datos["correo_id"])
        adjuntos = []
        if datos.get("factura_id"):
            f = self.factura(datos["factura_id"])
            m = self.mascota_de_factura(f)
            nombre = nombre_documento(m, "factura", f.fecha, self.empresa) if m else f"Factura {f.numero}.pdf"
            adjuntos.append(Adjunto(nombre, self.conta.pdf_factura(f.id)))
        estado = self.cartero.enviar(CorreoSaliente(c.de, f"Re: {c.asunto}", datos["texto"], adjuntos))
        self.buzon.marcar(c.id, "respondido")
        return f"Respuesta a {c.de}: {estado}."

    # ── PDFs que llegan por el chat ───────────────────────────────────
    def preparar_guardado(self, mascota_id: int, archivo_id: str, tipo: str, fecha: str) -> tuple[str, dict]:
        m = self.mascota(mascota_id)
        if archivo_id not in self.archivos:
            raise ErrorNegocio("No tengo ese archivo. Pide que lo envíen otra vez.")
        if tipo not in ("informe_medico", "factura"):
            raise ErrorNegocio("El tipo es informe_medico o factura.")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
            raise ErrorNegocio("La fecha va como AAAA-MM-DD (la de la consulta).")
        if any(d.tipo == tipo and d.fecha == fecha for d in self.docs.de_mascota(m.id)):
            raise ErrorNegocio(f"{m.nombre_completo} ya tiene un {tipo.replace('_', ' ')} del {fecha}. No se repite.")
        nombre = nombre_documento(m, tipo, fecha, self.empresa)
        return f"📁 Guardar en la carpeta de {m.nombre_completo}: «{nombre}»", {"mascota_id": m.id, "archivo_id": archivo_id, "tipo": tipo, "fecha": fecha}

    def ejecutar_guardado(self, datos: dict) -> str:
        m = self.mascota(datos["mascota_id"])
        archivo = self.archivos[datos["archivo_id"]]
        nombre = nombre_documento(m, datos["tipo"], datos["fecha"], self.empresa)
        doc = self.docs.guardar(m, datos["tipo"], datos["fecha"], nombre, archivo.contenido)
        self.archivos.pop(datos["archivo_id"], None)
        return f"Guardado en {doc.ruta}."
