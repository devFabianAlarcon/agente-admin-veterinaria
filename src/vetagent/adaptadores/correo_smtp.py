"""Envío por SMTP. Los clientes son inventados, así que TODO correo va a CORREO_PRUEBA (el destinatario original va en el asunto)."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from ..config import Config
from ..modelos import CorreoSaliente


class CarteroSmtp:
    def __init__(self, config: Config) -> None:
        if not config.correo_prueba:
            raise RuntimeError("ENVIAR_CORREOS=1 necesita CORREO_PRUEBA: los clientes son inventados y sus correos no existen.")
        self.config = config

    def enviar(self, correo: CorreoSaliente) -> str:
        msg = EmailMessage()
        msg["From"] = self.config.email_user
        msg["To"] = self.config.correo_prueba
        msg["Subject"] = f"[PRUEBA → {correo.para}] {correo.asunto}"
        msg.set_content(correo.cuerpo)
        for a in correo.adjuntos:
            principal, sub = a.tipo_mime.split("/", 1)
            msg.add_attachment(a.contenido, maintype=principal, subtype=sub, filename=a.nombre)
        with smtplib.SMTP(self.config.email_host, self.config.email_port, timeout=30) as smtp:
            smtp.starttls()
            smtp.login(self.config.email_user, self.config.email_pass)
            smtp.send_message(msg)
        return f"enviado a {self.config.correo_prueba} (prueba)"
