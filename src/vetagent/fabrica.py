"""Arma la aplicación según MODO: demo (memoria) o real (Supabase + QuickBooks sandbox + SMTP)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from langchain_core.language_models import BaseChatModel

from .adaptadores.memoria import BuzonEnMemoria, CarteroArchivo, ContabilidadEnMemoria, DocumentosEnMemoria, MascotasEnMemoria
from .agente import crear_agente, lector_pdf, modelo
from .aprobaciones import Cola
from .config import RAIZ, Config
from .herramientas import Herramientas
from .servicios import Servicios


@dataclass
class App:
    config: Config
    servicios: Servicios
    cola: Cola
    herramientas: Herramientas
    llm: BaseChatModel
    agente: object


def cola_para(s: Servicios) -> Cola:
    return Cola({
        "factura": s.ejecutar_factura,
        "pago": s.ejecutar_pago,
        "envio": s.ejecutar_envio,
        "respuesta": s.ejecutar_respuesta,
        "documento": s.ejecutar_guardado,
    })


def servicios_demo(config: Config, cartero=None, hoy=None) -> Servicios:
    mascotas = MascotasEnMemoria()
    return Servicios(mascotas, ContabilidadEnMemoria(), DocumentosEnMemoria(mascotas, config.empresa), BuzonEnMemoria(),
                     cartero or CarteroArchivo(RAIZ / "salida_correos"), config.empresa, config.tarifa_tarjeta,
                     hoy or (lambda: _hoy(config)))


def servicios_reales(config: Config) -> Servicios:
    from .adaptadores.correo_smtp import CarteroSmtp
    from .adaptadores.qbo import QuickBooksSandbox
    from .adaptadores.supabase_repo import BuzonSupabase, DocumentosSupabase, MascotasSupabase, cliente

    sb = cliente(config)
    cartero = CarteroSmtp(config) if config.enviar_correos else CarteroArchivo(RAIZ / "salida_correos")
    return Servicios(MascotasSupabase(sb), QuickBooksSandbox(config), DocumentosSupabase(sb, config.supabase_bucket), BuzonSupabase(sb),
                     cartero, config.empresa, config.tarifa_tarjeta, lambda: _hoy(config))


def _hoy(config: Config) -> date:
    return datetime.now(ZoneInfo(config.zona_horaria)).date()


def construir(config: Config | None = None, llm: BaseChatModel | None = None, servicios: Servicios | None = None) -> App:
    config = config or Config.desde_entorno()
    if servicios is None:
        servicios = servicios_reales(config) if config.modo == "real" else servicios_demo(config)
    llm = llm or modelo(config.modelo)
    cola = cola_para(servicios)
    herramientas = Herramientas(servicios, cola, lector_pdf(llm))
    agente = crear_agente(llm, herramientas.lista(), config.empresa, servicios.hoy())
    return App(config, servicios, cola, herramientas, llm, agente)
