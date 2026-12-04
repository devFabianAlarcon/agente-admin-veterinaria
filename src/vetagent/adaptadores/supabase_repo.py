"""Mascotas, documentos y correos de clientes en Supabase (tablas de supabase/esquema.sql y el bucket de documentos)."""
from __future__ import annotations

import secrets

from supabase import Client, create_client

from ..archivos import clave_storage, ruta_documento
from ..config import Config
from ..modelos import Correo, Documento, Dueno, Mascota


def cliente(config: Config) -> Client:
    if not config.supabase_url or not config.supabase_key:
        raise RuntimeError("MODO=real necesita SUPABASE_URL y SUPABASE_KEY en .env")
    return create_client(config.supabase_url, config.supabase_key)


class MascotasSupabase:
    def __init__(self, sb: Client) -> None:
        self.sb = sb

    def todas(self) -> list[Mascota]:
        filas = self.sb.table("mascotas").select("*, duenos(*)").execute().data
        cuenta: dict[int, int] = {}
        for f in filas:
            cuenta[f["dueno_id"]] = cuenta.get(f["dueno_id"], 0) + 1
        return [self._mascota(f, cuenta[f["dueno_id"]]) for f in filas]

    def obtener(self, mascota_id: int) -> Mascota | None:
        return next((m for m in self.todas() if m.id == int(mascota_id)), None)

    @staticmethod
    def _mascota(f: dict, hermanos: int) -> Mascota:
        d = f["duenos"]
        dueno = Dueno(d["id"], d["nombre"], d["apellido"], d["email"], d.get("telefono") or "", d.get("qbo_customer_id") or "")
        return Mascota(f["id"], f["nombre"], f["especie"], dueno, tuple(f.get("alias") or ()), hermanos)


class DocumentosSupabase:
    def __init__(self, sb: Client, bucket: str) -> None:
        self.sb, self.bucket = sb, bucket

    def de_mascota(self, mascota_id: int) -> list[Documento]:
        filas = self.sb.table("documentos").select("*").eq("mascota_id", mascota_id).execute().data
        return [Documento(f["mascota_id"], f["tipo"], f["fecha"], f["ruta"], f["archivo"]) for f in filas]

    def guardar(self, mascota: Mascota, tipo: str, fecha: str, nombre: str, contenido: bytes) -> Documento:
        ruta = ruta_documento(mascota, tipo, nombre)
        if self.sb.table("documentos").select("id").eq("ruta", ruta).execute().data:
            raise FileExistsError(f"ya existe {ruta}")
        archivo = clave_storage(mascota, tipo, fecha, "-" + secrets.token_hex(3))
        # upsert=false: Supabase rechaza sobrescribir; un archivo nunca se pisa
        self.sb.storage.from_(self.bucket).upload(archivo, contenido, {"content-type": "application/pdf", "upsert": "false"})
        self.sb.table("documentos").insert({"mascota_id": mascota.id, "tipo": tipo, "fecha": fecha, "ruta": ruta, "archivo": archivo}).execute()
        return Documento(mascota.id, tipo, fecha, ruta, archivo)

    def leer(self, documento: Documento) -> bytes:
        return self.sb.storage.from_(self.bucket).download(documento.archivo)


class BuzonSupabase:
    """Los correos de clientes (inventados) viven en la tabla correos: el agente nunca lee un buzón real."""

    def __init__(self, sb: Client) -> None:
        self.sb = sb

    def nuevos(self) -> list[Correo]:
        filas = self.sb.table("correos").select("*").eq("estado", "nuevo").order("recibido").execute().data
        return [self._correo(f) for f in filas]

    def obtener(self, correo_id: int) -> Correo | None:
        filas = self.sb.table("correos").select("*").eq("id", correo_id).execute().data
        return self._correo(filas[0]) if filas else None

    def marcar(self, correo_id: int, estado: str) -> None:
        self.sb.table("correos").update({"estado": estado}).eq("id", correo_id).execute()

    @staticmethod
    def _correo(f: dict) -> Correo:
        return Correo(f["id"], f["de"], f["asunto"], f["cuerpo"], str(f["recibido"]), f["estado"])
