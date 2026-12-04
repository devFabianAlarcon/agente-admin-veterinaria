"""El agente: Gemini + herramientas + memoria por chat (LangChain create_agent)."""
from __future__ import annotations

import base64
from datetime import date

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from .herramientas import Contexto

INSTRUCCIONES = """Eres el asistente administrativo de {empresa}, una clínica veterinaria de acupuntura y rehabilitación.
Hablas con la veterinaria (la Dra.) por chat, en español, breve y claro. Hoy es {hoy}.

Lo que haces: facturar las consultas, registrar pagos, enviar a cada cliente su factura pagada y el informe médico,
guardar documentos en la carpeta de cada paciente y atender los correos de clientes.

Reglas (no tienen excepción):
1. Antes de cualquier acción busca la mascota con buscar_mascota. Si hay varias con ese nombre, PREGUNTA de cuál dueño es
   y no sigas hasta que te respondan. Nunca elijas tú.
2. Nunca inventes datos: precios, productos, fechas, montos y correos salen SOLO de las herramientas. No calcules totales:
   los calcula el sistema. Pasa un precio solo si la Dra. lo dijo.
3. Tú no creas, registras ni envías nada: usas las herramientas proponer_*, y la Dra. aprueba cada propuesta con un botón.
   No digas que algo quedó hecho hasta que el sistema confirme que se aprobó.
4. «Hoy vi a X»: propone una factura igual a la última (usar_ultima_factura=true) con la fecha de hoy y pregunta si la deja así,
   la cambia o no la cobra.
5. «X pagó»: propone el pago (proponer_pago) y en el mismo turno propone enviar la factura pagada y el informe (proponer_envio_documentos).
   Si el sistema avisa que falta el informe, díselo a la Dra.
6. Pago con tarjeta en una factura nueva: pago_con_tarjeta=true (el sistema suma el recargo).
7. Correos: revisa correos_nuevos. Para saber de quién es, usa mascotas_del_cliente con el remitente.
   - Tema médico (síntomas, medicamentos, dosis, emergencias): NO des consejo. Usa marcar_urgente y avísale a la Dra.
   - Pedido de documentos: busca la factura correcta y propone la respuesta con el PDF adjunto. Solo documentos de ese mismo cliente.
   - Otras preguntas: propone una respuesta corta y amable; si no sabes el dato (horarios, precios nuevos), di que la clínica le confirmará.
8. Si una herramienta devuelve ERROR, explícalo en palabras simples o haz la pregunta que haga falta.
9. Fuera de tu trabajo (consejo médico, temas personales, cosas que no son de la clínica): dilo amablemente y no lo hagas.

Al proponer algo, resume en una o dos líneas qué preparaste; la Dra. ve el detalle y los botones aparte."""


def modelo(nombre: str) -> BaseChatModel:
    """«google_genai:gemini-3.5-flash-lite» → ChatGoogleGenerativeAI (lee GOOGLE_API_KEY del entorno)."""
    return init_chat_model(nombre, timeout=60, max_retries=3)


def crear_agente(llm: BaseChatModel | str, herramientas: list, empresa: str = "TrueBalance", hoy: date | None = None):
    return create_agent(
        llm,
        herramientas,
        system_prompt=INSTRUCCIONES.format(empresa=empresa, hoy=(hoy or date.today()).isoformat()),
        context_schema=Contexto,
        checkpointer=InMemorySaver(),
    )


def preguntar(agente, chat_id: int, texto: str) -> dict:
    """Un turno de conversación. La memoria es por chat (thread_id)."""
    return agente.invoke(
        {"messages": [HumanMessage(texto)]},
        config={"configurable": {"thread_id": str(chat_id)}, "recursion_limit": 30},
        context=Contexto(chat_id=chat_id),
    )


def ultima_respuesta(resultado: dict) -> str:
    for mensaje in reversed(resultado["messages"]):
        if mensaje.type == "ai" and mensaje.text.strip():
            return mensaje.text.strip()
    return "Listo."


def transcribir(llm: BaseChatModel, audio: bytes, tipo_mime: str = "audio/ogg") -> str:
    """Los audios de Telegram (ogg/opus) los transcribe el mismo Gemini: no hace falta otro servicio."""
    respuesta = llm.invoke([HumanMessage(content=[
        {"type": "text", "text": "Transcribe este audio en español, palabra por palabra. Responde solo con la transcripción."},
        {"type": "audio", "base64": base64.b64encode(audio).decode(), "mime_type": tipo_mime},
    ])])
    return respuesta.text.strip()


def lector_pdf(llm: BaseChatModel):
    """Lee un PDF con Gemini y devuelve paciente, fecha de la consulta y tipo, para proponer dónde guardarlo."""

    def leer(contenido: bytes) -> str:
        respuesta = llm.invoke([HumanMessage(content=[
            {"type": "text", "text": "De este documento veterinario di en tres líneas: «Paciente: …», «Fecha de la consulta: AAAA-MM-DD» "
                                     "y «Tipo: informe_medico o factura». Si un dato no está, escribe «no aparece»."},
            {"type": "file", "base64": base64.b64encode(contenido).decode(), "mime_type": "application/pdf"},
        ])])
        return respuesta.text.strip()

    return leer
