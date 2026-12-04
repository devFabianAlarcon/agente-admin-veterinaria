"""Autoriza el SANDBOX de QuickBooks una vez y guarda los tokens en .qbo_tokens.json.

    python scripts/qbo_autorizar.py

Abre el navegador, entras con tu cuenta de Intuit Developer, eliges la compañía de sandbox y listo.
Usa QBO_CLIENT_ID / QBO_CLIENT_SECRET (claves de Development) y QBO_REDIRECT_URI, que debe estar
registrado en la app de Intuit (http://localhost:3000/quickbooks/callback ya lo está).
"""
from __future__ import annotations

import json
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent.config import Config  # noqa: E402

config = Config.desde_entorno()
if not config.qbo_client_id or not config.qbo_client_secret:
    sys.exit("✖ Faltan QBO_CLIENT_ID y QBO_CLIENT_SECRET en .env")
estado = secrets.token_urlsafe(16)
redirect = urlparse(config.qbo_redirect_uri)
resultado: dict = {}


class Callback(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        q = parse_qs(urlparse(self.path).query)
        if urlparse(self.path).path != redirect.path:
            self.send_response(404)
            self.end_headers()
            return
        ok = q.get("state", [""])[0] == estado and "code" in q
        if ok:
            resultado.update(code=q["code"][0], realm_id=q["realmId"][0])
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(("✅ Listo, ya puedes cerrar esta pestaña." if ok else "✖ Algo falló; vuelve a correr el script.").encode())

    def log_message(self, *args):
        pass


url = "https://appcenter.intuit.com/connect/oauth2?" + urlencode({
    "client_id": config.qbo_client_id, "response_type": "code", "scope": "com.intuit.quickbooks.accounting",
    "redirect_uri": config.qbo_redirect_uri, "state": estado,
})
print("Abriendo el navegador para autorizar el sandbox…\nSi no se abre, entra a:\n" + url)
webbrowser.open(url)
servidor = HTTPServer((redirect.hostname or "localhost", redirect.port or 80), Callback)
while not resultado:
    servidor.handle_request()

r = httpx.post("https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer", auth=(config.qbo_client_id, config.qbo_client_secret),
               data={"grant_type": "authorization_code", "code": resultado["code"], "redirect_uri": config.qbo_redirect_uri},
               headers={"Accept": "application/json"}, timeout=30)
if r.status_code != 200:
    sys.exit(f"✖ Intuit respondió {r.status_code}: {r.text[:300]}")
t = r.json()
config.qbo_tokens_file.write_text(json.dumps({"realm_id": resultado["realm_id"], "access_token": t["access_token"],
                                              "refresh_token": t["refresh_token"], "expira": time.time() + t["expires_in"]}, indent=2))
config.qbo_tokens_file.chmod(0o600)
print(f"✅ Sandbox autorizado (compañía {resultado['realm_id']}). Tokens en {config.qbo_tokens_file.name}")
