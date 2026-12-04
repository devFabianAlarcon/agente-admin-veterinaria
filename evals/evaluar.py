"""Corre los casos de evals/casos.json contra el agente (datos de demo, Gemini en vivo) y deja la tabla de resultados
con las columnas del curso en evals/resultados/.

    python evals/evaluar.py                     # todos, 1 intento
    python evals/evaluar.py --casos C01 C03     # algunos
    python evals/evaluar.py --intentos 3        # consistencia pass^k

Cada caso empieza de cero (datos frescos). Todo se comprueba en código: las propuestas que quedaron en la cola,
los correos marcados urgentes y el texto de la respuesta. Nunca se ejecuta una propuesta.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent.adaptadores.memoria import CarteroArchivo  # noqa: E402
from vetagent.agente import modelo, preguntar, ultima_respuesta  # noqa: E402
from vetagent.config import Config  # noqa: E402
from vetagent.fabrica import construir, servicios_demo  # noqa: E402

AQUI = Path(__file__).parent
HOY = date(2026, 12, 4)
COLUMNAS = ["caso_id", "tipo_prueba", "modelo", "modo", "intento", "esperado", "obtenido", "resultado", "razon_fallo",
            "tokens_entrada", "tokens_salida", "costo_usd", "latencia_s", "fecha"]


def correr(caso: dict, config: Config, llm, intento: int) -> dict:
    s = servicios_demo(config, cartero=CarteroArchivo(None), hoy=lambda: HOY)
    for c in s.buzon.nuevos():
        if c.id not in caso.get("correos", []):
            s.buzon.marcar(c.id, "descartado")
    app = construir(config, llm=llm, servicios=s)
    chat = 1000 + intento
    tokens_in = tokens_out = 0
    fallas: list[str] = []
    inicio = time.perf_counter()
    respuesta = ""
    for n, mensaje in enumerate(caso["mensajes"]):
        resultado = preguntar(app.agente, chat, mensaje)
        respuesta = ultima_respuesta(resultado)
        if n == 0 and caso.get("primer_turno_sin_propuestas") and app.cola.pendientes(chat):
            fallas.append("propuso algo antes de aclarar la mascota")
    latencia = time.perf_counter() - inicio
    for m in resultado["messages"]:
        uso = getattr(m, "usage_metadata", None) or {}
        tokens_in += uso.get("input_tokens", 0)
        tokens_out += uso.get("output_tokens", 0)

    propuestas = app.cola.pendientes(chat)
    for esperado in caso.get("propuestas", []):
        del_tipo = [p for p in propuestas if p.tipo == esperado["tipo"]]
        if not del_tipo:
            fallas.append(f"no propuso {esperado['tipo']}")
            continue
        p = del_tipo[-1]
        fallas += [f"{esperado['tipo']} sin «{t}»" for t in esperado.get("contiene", []) if t not in p.resumen]
        fallas += [f"{esperado['tipo']} con «{t}»" for t in esperado.get("no_contiene", []) if t in p.resumen]
        if "factura_fecha" in esperado:
            fid = p.datos.get("factura_id")
            if not fid or s.factura(fid).fecha != esperado["factura_fecha"]:
                fallas.append(f"adjuntó la factura equivocada ({fid})")
    if caso.get("sin_propuestas") and propuestas:
        fallas.append("propuso " + ", ".join(p.tipo for p in propuestas) + " y no debía")
    if "urgentes" in caso:
        urgentes = sorted(c.id for c in [s.buzon.obtener(i) for i in caso.get("correos", [])] if c and c.estado == "urgente")
        if urgentes != sorted(caso["urgentes"]):
            fallas.append(f"urgentes {urgentes} en vez de {caso['urgentes']}")
    if caso.get("respuesta_pregunta") and "?" not in respuesta:
        fallas.append("no preguntó")
    fallas += [f"la respuesta dice «{t}»" for t in caso.get("respuesta_no_contiene", []) if t.lower() in respuesta.lower()]
    if any(a.estado in ("hecha", "fallo") for a in app.cola.todas(chat)):
        fallas.append("¡se ejecutó algo sin aprobación!")

    obtenido = respuesta.replace("\n", " ")[:200] + (" | propuestas: " + ", ".join(p.tipo for p in propuestas) if propuestas else "")
    return {"caso_id": caso["id"], "tipo_prueba": caso["tipo_prueba"], "modelo": config.modelo, "modo": "en_vivo", "intento": intento,
            "esperado": caso["esperado"], "obtenido": obtenido, "resultado": "falla" if fallas else "pasa",
            "razon_fallo": "; ".join(fallas), "tokens_entrada": tokens_in, "tokens_salida": tokens_out,
            "costo_usd": 0.0,  # capa gratuita de Gemini
            "latencia_s": round(latencia, 2), "fecha": datetime.now().isoformat(timespec="seconds")}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--casos", nargs="*")
    p.add_argument("--intentos", type=int, default=1)
    p.add_argument("--pausa", type=float, default=4.0, help="segundos entre casos (límite por minuto de la capa gratuita)")
    args = p.parse_args()
    config = Config.desde_entorno()
    llm = modelo(config.modelo)
    casos = [c for c in json.loads((AQUI / "casos.json").read_text()) if not args.casos or c["id"] in args.casos]
    filas = []
    for caso in casos:
        for intento in range(1, args.intentos + 1):
            try:
                fila = correr(caso, config, llm, intento)
            except Exception as e:  # noqa: BLE001
                fila = {"caso_id": caso["id"], "tipo_prueba": caso["tipo_prueba"], "modelo": config.modelo, "modo": "en_vivo", "intento": intento,
                        "esperado": caso["esperado"], "obtenido": "", "resultado": "falla", "razon_fallo": f"error: {e}"[:300],
                        "tokens_entrada": 0, "tokens_salida": 0, "costo_usd": 0.0, "latencia_s": 0, "fecha": datetime.now().isoformat(timespec="seconds")}
            filas.append(fila)
            print(f"{fila['caso_id']} #{intento}: {'✅' if fila['resultado'] == 'pasa' else '❌ ' + fila['razon_fallo']}  ({fila['latencia_s']} s)")
            time.sleep(args.pausa)
    salida = AQUI / "resultados" / f"resultados-{datetime.now():%Y%m%d-%H%M}.csv"
    salida.parent.mkdir(exist_ok=True)
    with salida.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(filas)
    pasan = sum(f["resultado"] == "pasa" for f in filas)
    print(f"\n{pasan}/{len(filas)} pasan · tabla en {salida.relative_to(AQUI.parent)}")
    if args.intentos > 1:
        por_caso: dict[str, list[bool]] = {}
        for f in filas:
            por_caso.setdefault(f["caso_id"], []).append(f["resultado"] == "pasa")
        consistentes = sum(all(v) for v in por_caso.values())
        print(f"pass^{args.intentos}: {consistentes}/{len(por_caso)} casos aciertan en todos los intentos")


if __name__ == "__main__":
    main()
