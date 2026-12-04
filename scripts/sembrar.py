"""Siembra los datos INVENTADOS de src/vetagent/semilla.py en el sandbox de QuickBooks y en Supabase.

    python scripts/sembrar.py

Se puede correr varias veces: busca antes de crear (productos y clientes por nombre, facturas por cliente + fecha + memo).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent import semilla  # noqa: E402
from vetagent.adaptadores.qbo import QuickBooksSandbox  # noqa: E402
from vetagent.adaptadores.supabase_repo import cliente  # noqa: E402
from vetagent.archivos import clave_storage, nombre_documento, ruta_documento  # noqa: E402
from vetagent.config import Config  # noqa: E402
from vetagent.dinero import redondear  # noqa: E402
from vetagent.modelos import Dueno, Mascota  # noqa: E402
from vetagent.pdf_simple import pdf_de_texto  # noqa: E402

config = Config.desde_entorno()
qbo = QuickBooksSandbox(config)
sb = cliente(config)


def comillas(texto: str) -> str:
    return texto.replace("'", "\\'")


# 1. Productos (Items) — necesitan una cuenta de ingresos
cuenta = qbo.consulta("SELECT * FROM Account WHERE AccountType = 'Income'")[0]["Id"]
items = {}
for p in semilla.PRODUCTOS:
    existente = qbo.consulta(f"SELECT * FROM Item WHERE Name = '{comillas(p['nombre'])}'")
    item = existente[0] if existente else qbo.crear("Item", {"Name": p["nombre"], "Type": p["tipo"], "UnitPrice": p["precio"],
                                                             "IncomeAccountRef": {"value": cuenta}})
    items[p["clave"]] = item["Id"]
    print(("· ya estaba " if existente else "✚ producto ") + p["nombre"])

# 2. Dueños → Customers del sandbox, y las tablas de Supabase
clientes = {}
for d in semilla.DUENOS:
    nombre = f"{d['nombre']} {d['apellido']}"
    existente = qbo.consulta(f"SELECT * FROM Customer WHERE DisplayName = '{comillas(nombre)}'")
    c = existente[0] if existente else qbo.crear("Customer", {"DisplayName": nombre, "GivenName": d["nombre"], "FamilyName": d["apellido"],
                                                              "PrimaryEmailAddr": {"Address": d["email"]}})
    clientes[d["id"]] = c["Id"]
    sb.table("duenos").upsert({**d, "qbo_customer_id": c["Id"]}).execute()
    print(("· ya estaba " if existente else "✚ cliente ") + nombre)
sb.table("mascotas").upsert(semilla.MASCOTAS).execute()
sb.table("correos").upsert([{**c, "estado": "nuevo"} for c in semilla.CORREOS]).execute()
print(f"✚ Supabase: {len(semilla.DUENOS)} dueños, {len(semilla.MASCOTAS)} mascotas, {len(semilla.CORREOS)} correos")

# 3. Facturas históricas (y su pago si estaba pagada)
for f in semilla.FACTURAS:
    cid = clientes[f["dueno_id"]]
    ya = [x for x in qbo.consulta(f"SELECT * FROM Invoice WHERE CustomerRef = '{cid}' AND TxnDate = '{f['fecha']}'")
          if (x.get("CustomerMemo") or {}).get("value") == f["memo"]]
    if ya:
        print(f"· ya estaba la factura de {f['memo']} del {f['fecha']}")
        continue
    lineas = [{"DetailType": "SalesItemLineDetail", "Amount": redondear(q * precio),
               "SalesItemLineDetail": {"ItemRef": {"value": items[clave]}, "Qty": q, "UnitPrice": precio}} for clave, q, precio in f["lineas"]]
    inv = qbo.crear("Invoice", {"CustomerRef": {"value": cid}, "TxnDate": f["fecha"], "CustomerMemo": {"value": f["memo"]}, "Line": lineas})
    if f["pagada"]:
        qbo.crear("Payment", {"CustomerRef": {"value": cid}, "TotalAmt": inv["TotalAmt"], "TxnDate": f["fecha"],
                              "Line": [{"Amount": inv["TotalAmt"], "LinkedTxn": [{"TxnId": inv["Id"], "TxnType": "Invoice"}]}]})
    print(f"✚ factura #{inv.get('DocNumber', inv['Id'])} {f['memo']} {f['fecha']} {'(pagada)' if f['pagada'] else '(pendiente)'}")

# 4. Informes médicos de ejemplo en Storage
duenos = {d["id"]: d for d in semilla.DUENOS}
datos = {m["id"]: m for m in semilla.MASCOTAS}
for mascota_id, fecha in semilla.INFORMES:
    m = datos[mascota_id]
    d = duenos[m["dueno_id"]]
    mascota = Mascota(m["id"], m["nombre"], m["especie"], Dueno(d["id"], d["nombre"], d["apellido"], d["email"]))
    ruta = ruta_documento(mascota, "informe_medico", nombre_documento(mascota, "informe_medico", fecha, config.empresa))
    if sb.table("documentos").select("id").eq("ruta", ruta).execute().data:
        print(f"· ya estaba {ruta}")
        continue
    archivo = clave_storage(mascota, "informe_medico", fecha, "-semilla")
    sb.storage.from_(config.supabase_bucket).upload(archivo, pdf_de_texto(semilla.informe_medico(m, d, fecha)),
                                                    {"content-type": "application/pdf", "upsert": "true"})
    sb.table("documentos").insert({"mascota_id": mascota_id, "tipo": "informe_medico", "fecha": fecha, "ruta": ruta, "archivo": archivo}).execute()
    print(f"✚ {ruta}")

print("✅ Datos de prueba listos.")
