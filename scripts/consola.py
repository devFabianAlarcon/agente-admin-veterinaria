"""Hablar con el agente en la terminal, sin Telegram (necesita GOOGLE_API_KEY).

    python scripts/consola.py

Escribe como la Dra. Comandos: /ok <id> aprueba · /no <id> rechaza · /pendientes · /correos · /salir
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vetagent.agente import preguntar, ultima_respuesta  # noqa: E402
from vetagent.aprobaciones import ErrorNegocio  # noqa: E402
from vetagent.fabrica import construir  # noqa: E402

CHAT = 1
app = construir()
print(f"Asistente en modo {app.config.modo} con {app.config.modelo}. /salir para terminar.\n")


def mostrar_propuestas() -> None:
    for a in app.cola.sin_mostrar(CHAT):
        print(f"\n┌─ propuesta {a.id} ─ /ok {a.id}  ·  /no {a.id}\n" + "\n".join(f"│ {l}" for l in a.resumen.splitlines()) + "\n└─")


while True:
    try:
        entrada = input("\nDra. › ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if not entrada:
        continue
    if entrada == "/salir":
        break
    if entrada.startswith(("/ok ", "/no ")):
        try:
            a = app.cola.aprobar(entrada[4:].strip(), CHAT) if entrada.startswith("/ok") else app.cola.rechazar(entrada[4:].strip(), CHAT)
            print(f"→ {a.estado}. {a.resultado}")
        except ErrorNegocio as e:
            print(f"→ {e}")
        continue
    if entrada == "/pendientes":
        for a in app.cola.pendientes(CHAT):
            print(f"· {a.id}: {a.resumen.splitlines()[0]}")
        continue
    if entrada == "/correos":
        entrada = "[Sistema] Revisa los correos nuevos de clientes y atiende cada uno según las reglas."
    respuesta = ultima_respuesta(preguntar(app.agente, CHAT, entrada))
    print(f"\nAsistente › {respuesta}")
    for aviso in app.herramientas.avisos_de(CHAT):
        print(aviso)
    mostrar_propuestas()
