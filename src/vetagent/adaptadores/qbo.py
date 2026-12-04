"""QuickBooks Online — SOLO el sandbox (sandbox-quickbooks.api.intuit.com).

Los tokens los crea scripts/qbo_autorizar.py y se guardan en .qbo_tokens.json (fuera de git).
El access token dura 1 hora y el refresh token rota: cada renovación guarda el nuevo.
"""
from __future__ import annotations

import json
import time
from typing import Any

import httpx

from ..config import Config
from ..dinero import redondear
from ..modelos import Factura, Linea, Producto

API = "https://sandbox-quickbooks.api.intuit.com/v3/company/{realm}"
TOKENS = "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
VERSION = "75"


class ErrorQuickBooks(RuntimeError):
    pass


class QuickBooksSandbox:
    def __init__(self, config: Config, http: httpx.Client | None = None) -> None:
        self.config = config
        self.http = http or httpx.Client(timeout=30)
        if not config.qbo_tokens_file.exists():
            raise ErrorQuickBooks("Falta autorizar el sandbox: corre  python scripts/qbo_autorizar.py")
        self.tokens = json.loads(config.qbo_tokens_file.read_text())
        self._productos: list[Producto] | None = None

    # ── HTTP ──────────────────────────────────────────────────────────
    def _token(self) -> str:
        if self.tokens.get("expira", 0) - 60 > time.time():
            return self.tokens["access_token"]
        r = self.http.post(TOKENS, auth=(self.config.qbo_client_id, self.config.qbo_client_secret),
                           data={"grant_type": "refresh_token", "refresh_token": self.tokens["refresh_token"]},
                           headers={"Accept": "application/json"})
        if r.status_code != 200:
            raise ErrorQuickBooks(f"No pude renovar el token del sandbox ({r.status_code}). Vuelve a correr scripts/qbo_autorizar.py")
        nuevo = r.json()
        self.tokens.update(access_token=nuevo["access_token"], refresh_token=nuevo["refresh_token"], expira=time.time() + nuevo["expires_in"])
        self.config.qbo_tokens_file.write_text(json.dumps(self.tokens, indent=2))
        self.config.qbo_tokens_file.chmod(0o600)
        return self.tokens["access_token"]

    def _url(self, ruta: str) -> str:
        return API.format(realm=self.tokens["realm_id"]) + ruta

    def _pedir(self, metodo: str, ruta: str, **kw) -> httpx.Response:
        kw["headers"] = {"Accept": "application/json", **kw.get("headers", {}), "Authorization": f"Bearer {self._token()}"}
        kw.setdefault("params", {})["minorversion"] = VERSION
        r = self.http.request(metodo, self._url(ruta), **kw)
        if r.status_code >= 400:
            raise ErrorQuickBooks(f"QuickBooks {r.status_code}: {r.text[:300]}")
        return r

    def consulta(self, sql: str) -> list[dict[str, Any]]:
        """SELECT paginado (QuickBooks devuelve máximo 1000 por página)."""
        filas, inicio = [], 1
        while True:
            r = self._pedir("GET", "/query", params={"query": f"{sql} STARTPOSITION {inicio} MAXRESULTS 1000"}).json()["QueryResponse"]
            pagina = next((v for k, v in r.items() if isinstance(v, list)), [])
            filas += pagina
            if len(pagina) < 1000:
                return filas
            inicio += 1000

    def crear(self, entidad: str, cuerpo: dict) -> dict:
        return self._pedir("POST", f"/{entidad.lower()}", json=cuerpo).json()[entidad]

    # ── Contabilidad ──────────────────────────────────────────────────
    def productos(self) -> list[Producto]:
        if self._productos is None:
            self._productos = [Producto(i["Id"], i["Name"], float(i.get("UnitPrice", 0) or 0), i.get("Type", "Service"))
                               for i in self.consulta("SELECT * FROM Item WHERE Active = true")]
        return self._productos

    @staticmethod
    def _factura(d: dict) -> Factura:
        lineas = tuple(
            Linea(l["SalesItemLineDetail"]["ItemRef"]["value"], l["SalesItemLineDetail"]["ItemRef"].get("name", ""),
                  float(l["SalesItemLineDetail"].get("Qty", 1) or 1), float(l["SalesItemLineDetail"].get("UnitPrice", l["Amount"]) or 0))
            for l in d.get("Line", []) if l.get("DetailType") == "SalesItemLineDetail"
        )
        return Factura(d["Id"], d.get("DocNumber", d["Id"]), d["CustomerRef"]["value"], d["TxnDate"],
                       (d.get("CustomerMemo") or {}).get("value", ""), lineas, float(d["TotalAmt"]), float(d["Balance"]),
                       (d.get("BillEmail") or {}).get("Address", ""))

    def facturas_de_cliente(self, cliente_id: str) -> list[Factura]:
        return [self._factura(d) for d in self.consulta(f"SELECT * FROM Invoice WHERE CustomerRef = '{int(cliente_id)}'")]

    def factura(self, factura_id: str) -> Factura | None:
        try:
            return self._factura(self._pedir("GET", f"/invoice/{int(factura_id)}").json()["Invoice"])
        except ErrorQuickBooks:
            return None

    def crear_factura(self, cliente_id: str, fecha: str, memo: str, lineas: list[Linea]) -> Factura:
        cuerpo = {
            "CustomerRef": {"value": cliente_id},
            "TxnDate": fecha,
            "CustomerMemo": {"value": memo},
            "Line": [{"DetailType": "SalesItemLineDetail", "Amount": redondear(l.cantidad * l.precio), "Description": l.nombre,
                      "SalesItemLineDetail": {"ItemRef": {"value": l.producto_id}, "Qty": l.cantidad, "UnitPrice": l.precio}}
                     for l in lineas],
        }
        return self._factura(self.crear("Invoice", cuerpo))

    def registrar_pago(self, factura: Factura, monto: float, nota: str) -> str:
        pago = self.crear("Payment", {
            "CustomerRef": {"value": factura.cliente_id},
            "TotalAmt": monto,
            "PrivateNote": nota,
            "Line": [{"Amount": monto, "LinkedTxn": [{"TxnId": factura.id, "TxnType": "Invoice"}]}],
        })
        return pago["Id"]

    def enviar_factura(self, factura_id: str, email: str) -> None:
        destino = self.config.correo_prueba or email
        self._pedir("POST", f"/invoice/{int(factura_id)}/send", params={"sendTo": destino}, headers={"Content-Type": "application/octet-stream"})

    def pdf_factura(self, factura_id: str) -> bytes:
        return self._pedir("GET", f"/invoice/{int(factura_id)}/pdf", headers={"Accept": "application/pdf"}).content
