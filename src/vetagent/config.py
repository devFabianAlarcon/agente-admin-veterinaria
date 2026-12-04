"""Configuración desde .env. Nunca imprime claves."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    modo: str = "demo"
    modelo: str = "google_genai:gemini-3.5-flash-lite"
    telegram_token: str = ""
    usuarios_permitidos: frozenset[int] = field(default_factory=frozenset)
    supabase_url: str = ""
    supabase_key: str = ""
    supabase_bucket: str = "documentos"
    qbo_client_id: str = ""
    qbo_client_secret: str = ""
    qbo_redirect_uri: str = "http://localhost:3000/quickbooks/callback"
    qbo_tokens_file: Path = RAIZ / ".qbo_tokens.json"
    enviar_correos: bool = False
    correo_prueba: str = ""
    email_host: str = "smtp.gmail.com"
    email_port: int = 587
    email_user: str = ""
    email_pass: str = ""
    empresa: str = "TrueBalance"
    tarifa_tarjeta: float = 0.0299
    zona_horaria: str = "America/New_York"

    @classmethod
    def desde_entorno(cls) -> "Config":
        load_dotenv(RAIZ / ".env")
        e = os.environ.get
        ids = frozenset(int(x) for x in e("TELEGRAM_USUARIOS_PERMITIDOS", "").replace(" ", "").split(",") if x.isdigit())
        tokens = Path(e("QBO_TOKENS_FILE", ".qbo_tokens.json"))
        return cls(
            modo=e("MODO", "demo").strip().lower(),
            modelo=e("MODELO", cls.modelo),
            telegram_token=e("TELEGRAM_BOT_TOKEN", ""),
            usuarios_permitidos=ids,
            supabase_url=e("SUPABASE_URL", ""),
            supabase_key=e("SUPABASE_KEY", ""),
            supabase_bucket=e("SUPABASE_BUCKET", "documentos"),
            qbo_client_id=e("QBO_CLIENT_ID", ""),
            qbo_client_secret=e("QBO_CLIENT_SECRET", ""),
            qbo_redirect_uri=e("QBO_REDIRECT_URI", cls.qbo_redirect_uri),
            qbo_tokens_file=tokens if tokens.is_absolute() else RAIZ / tokens,
            enviar_correos=e("ENVIAR_CORREOS", "0") == "1",
            correo_prueba=e("CORREO_PRUEBA", ""),
            email_host=e("EMAIL_HOST", "smtp.gmail.com"),
            email_port=int(e("EMAIL_PORT", "587") or 587),
            email_user=e("EMAIL_USER", ""),
            email_pass=e("EMAIL_PASS", ""),
            empresa=e("EMPRESA", "TrueBalance"),
            tarifa_tarjeta=float(e("TARIFA_TARJETA", "0.0299") or 0.0299),
            zona_horaria=e("ZONA_HORARIA", "America/New_York"),
        )
