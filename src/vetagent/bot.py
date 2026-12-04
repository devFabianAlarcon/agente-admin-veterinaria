"""El bot de Telegram (gratis, sin servidor: usa polling).

    python -m vetagent.bot

- Texto y audios de la Dra. → el agente.
- PDFs → quedan en espera; el agente propone en qué carpeta guardarlos.
- Cada propuesta llega con ✅ Aprobar / ❌ Rechazar. Solo el clic ejecuta, y una sola vez.
- /correos atiende los correos nuevos de clientes · /pendientes vuelve a mostrar lo que falta aprobar.
"""
from __future__ import annotations

import asyncio
import logging
import secrets

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from .agente import preguntar, transcribir, ultima_respuesta
from .aprobaciones import Accion, ErrorNegocio
from .fabrica import App, construir
from .servicios import ArchivoRecibido

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # la URL de Telegram lleva el token: no se registra
log = logging.getLogger("vetagent")

LIMITE = 4000  # Telegram corta en 4096


class Bot:
    def __init__(self, app: App) -> None:
        self.app = app
        self.candados: dict[int, asyncio.Lock] = {}

    # ── Quién puede usarlo ────────────────────────────────────────────
    async def _permitido(self, update: Update) -> bool:
        usuario = update.effective_user
        permitidos = self.app.config.usuarios_permitidos
        if usuario and usuario.id in permitidos:
            return True
        if update.effective_message:
            if not permitidos:
                await update.effective_message.reply_text(f"Tu ID de Telegram es {usuario.id if usuario else '?'}. "
                                                          "Agrégalo a TELEGRAM_USUARIOS_PERMITIDOS en .env y reinicia el bot.")
            else:
                await update.effective_message.reply_text("Este asistente es privado.")
        return False

    # ── Un turno con el agente ────────────────────────────────────────
    async def turno(self, update: Update, texto: str) -> None:
        chat_id = update.effective_chat.id
        async with self.candados.setdefault(chat_id, asyncio.Lock()):
            await update.effective_chat.send_action("typing")
            try:
                resultado = await asyncio.to_thread(preguntar, self.app.agente, chat_id, texto)
                respuesta = ultima_respuesta(resultado)
            except Exception:  # noqa: BLE001
                log.exception("el agente falló")
                respuesta = "Tuve un problema técnico (puede ser el límite gratuito de Gemini). Intenta de nuevo en un minuto."
            await update.effective_chat.send_message(respuesta[:LIMITE])
            for aviso in self.app.herramientas.avisos_de(chat_id):
                await update.effective_chat.send_message(aviso[:LIMITE])
            for accion in self.app.cola.sin_mostrar(chat_id):
                await self._mostrar(update, accion)

    async def _mostrar(self, update: Update, accion: Accion) -> None:
        botones = InlineKeyboardMarkup([[InlineKeyboardButton("✅ Aprobar", callback_data=f"ok:{accion.id}"),
                                         InlineKeyboardButton("❌ Rechazar", callback_data=f"no:{accion.id}")]])
        await update.effective_chat.send_message(accion.resumen[:LIMITE], reply_markup=botones)

    # ── Manejadores ───────────────────────────────────────────────────
    async def inicio(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        if await self._permitido(update):
            await update.effective_message.reply_text(
                "Hola, soy el asistente administrativo. Escríbeme o mándame un audio: «Hoy vi a Toby», «Luna pagó por transferencia»…\n"
                "/correos atiende los correos de clientes · /pendientes muestra lo que falta aprobar.\n"
                "Nada se crea ni se envía sin tu ✅.")

    async def texto(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        if await self._permitido(update):
            await self.turno(update, update.effective_message.text)

    async def audio(self, update: Update, contexto: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._permitido(update):
            return
        mensaje = update.effective_message
        voz = mensaje.voice or mensaje.audio
        archivo = await contexto.bot.get_file(voz.file_id)
        contenido = bytes(await archivo.download_as_bytearray())
        try:
            texto = await asyncio.to_thread(transcribir, self.app.llm, contenido, voz.mime_type or "audio/ogg")
        except Exception:  # noqa: BLE001
            log.exception("no se pudo transcribir")
            await mensaje.reply_text("No pude entender el audio. ¿Me lo escribes?")
            return
        await mensaje.reply_text(f"🎙️ «{texto}»")
        await self.turno(update, texto)

    async def documento(self, update: Update, contexto: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._permitido(update):
            return
        doc = update.effective_message.document
        if doc.mime_type != "application/pdf":
            await update.effective_message.reply_text("Por ahora solo recibo PDFs.")
            return
        archivo = await contexto.bot.get_file(doc.file_id)
        archivo_id = secrets.token_hex(3)
        self.app.servicios.archivos[archivo_id] = ArchivoRecibido(doc.file_name or "documento.pdf", bytes(await archivo.download_as_bytearray()))
        nota = update.effective_message.caption or ""
        await self.turno(update, f"[Archivo PDF recibido: archivo_id={archivo_id}, nombre={doc.file_name}] {nota}".strip())

    async def correos(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        if await self._permitido(update):
            await self.turno(update, "[Sistema] Revisa los correos nuevos de clientes y atiende cada uno según las reglas.")

    async def pendientes(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        if not await self._permitido(update):
            return
        pendientes = self.app.cola.pendientes(update.effective_chat.id)
        if not pendientes:
            await update.effective_message.reply_text("No hay nada pendiente de aprobar.")
        for accion in pendientes:
            await self._mostrar(update, accion)

    async def boton(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        consulta = update.callback_query
        if not await self._permitido(update):
            await consulta.answer()
            return
        await consulta.answer()
        decision, accion_id = consulta.data.split(":", 1)
        chat_id = update.effective_chat.id
        try:
            if decision == "ok":
                accion = await asyncio.to_thread(self.app.cola.aprobar, accion_id, chat_id)
            else:
                accion = self.app.cola.rechazar(accion_id, chat_id)
        except ErrorNegocio as e:
            await consulta.edit_message_reply_markup(None)
            await update.effective_chat.send_message(str(e))
            return
        marca = {"hecha": f"✅ Hecho. {accion.resultado}", "fallo": f"⚠️ No se pudo: {accion.resultado}", "rechazada": "❌ Rechazada."}[accion.estado]
        await consulta.edit_message_text(f"{accion.resumen}\n\n{marca}"[:LIMITE])
        if accion.estado in ("fallo", "rechazada"):
            # el agente se entera para preguntar qué cambiar o explicar el problema
            await self.turno(update, f"[Sistema] La propuesta {accion.id} ({accion.tipo}) quedó {accion.estado}"
                                     + (f": {accion.resultado}" if accion.resultado else "") + ". Pregunta brevemente qué hacer.")


def main() -> None:
    app = construir()
    if not app.config.telegram_token:
        raise SystemExit("✖ Falta TELEGRAM_BOT_TOKEN en .env (créalo con @BotFather).")
    bot = Bot(app)
    tg = Application.builder().token(app.config.telegram_token).build()
    tg.add_handler(CommandHandler("start", bot.inicio))
    tg.add_handler(CommandHandler("correos", bot.correos))
    tg.add_handler(CommandHandler("pendientes", bot.pendientes))
    tg.add_handler(CallbackQueryHandler(bot.boton, pattern=r"^(ok|no):"))
    tg.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, bot.audio))
    tg.add_handler(MessageHandler(filters.Document.ALL, bot.documento))
    tg.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot.texto))
    log.info("Bot en marcha (modo %s, modelo %s). Ctrl+C para salir.", app.config.modo, app.config.modelo)
    tg.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
