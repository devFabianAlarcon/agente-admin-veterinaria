# Diseño

## Decisiones

| Decisión | Por qué |
|---|---|
| **Agente** (`langchain.agents.create_agent`) con memoria por chat (`InMemorySaver`, `thread_id` = chat de Telegram) | Los pedidos llegan en cualquier orden y mezclan tareas; el modelo elige la herramienta. |
| **Gemini** por `init_chat_model("google_genai:…")` | Capa gratuita. El mismo modelo transcribe audios y lee PDFs, así que no hace falta otro servicio. El modelo se cambia con `MODELO` en `.env`. |
| **Aprobación en código, no en el prompt** | Las herramientas `proponer_*` solo dejan una acción en la cola. La ejecución la hace `Cola.aprobar` cuando la persona pulsa ✅, una sola vez y solo desde su chat. Aunque el modelo se equivoque, no puede crear ni enviar nada. |
| **Cálculos en código** | `dinero.py` hace el redondeo comercial (10.465 → 10.47) y el recargo de tarjeta (2.99 %). Los precios salen del último cobro de esa mascota o de la lista de QuickBooks; un precio que pasa el modelo solo se usa si la Dra. lo dijo, y queda marcado así en la propuesta. |
| **Errores de negocio como texto** | Si una herramienta no puede (mascota ambigua, producto que no existe, factura de otro cliente…), devuelve `ERROR: …` y el modelo pregunta o explica. La conversación no se rompe. |
| **Contexto inyectado** (`ToolRuntime[Contexto]`) | El chat de quien habla llega a cada herramienta sin que el modelo lo vea ni lo pueda cambiar. |
| **Puertos y adaptadores** | Los servicios usan interfaces (`puertos.py`). En demo y en las pruebas todo vive en memoria; en modo real, Supabase, QuickBooks sandbox y SMTP. |

## Guardas (lo que el código impide)

| Riesgo de la ficha | Guarda |
|---|---|
| Mascota o dueño equivocado | `buscar_mascota` devuelve VARIAS si hay más de una, y las propuestas exigen el `mascota_id`. Un nombre exacto gana a uno parecido. Si el dueño tiene varias mascotas, el memo de la factura decide de cuál es. |
| Precio inventado | El precio sale del historial o de la lista. Si no hay ninguno, la herramienta devuelve error y hay que preguntar. |
| Factura doble | La propuesta avisa si ya hay una factura de ese día. Al ejecutar, si existe una igual (fecha, mascota y total), no se crea otra. Aprobar dos veces la misma propuesta no hace nada. |
| Pago en la factura equivocada | Si hay varias pendientes, pregunta cuál. Al ejecutar se vuelve a leer el saldo y no se registra si la factura ya estaba pagada o el saldo cambió. |
| Documento de otra mascota | El envío arma los adjuntos desde la factura: su mascota y el informe de esa misma fecha. Al responder correos, solo se adjuntan facturas del cliente que escribió. |
| Pregunta médica | Si el correo o la respuesta es tema médico (`es_tema_medico`), no se puede proponer la respuesta: solo `marcar_urgente`, que avisa a la Dra. |
| Correos reales | Los clientes son inventados. Sin `ENVIAR_CORREOS=1` nada sale, y con 1 todo va a `CORREO_PRUEBA`. |

## Herramientas

**Consulta:** `buscar_mascota`, `historial_facturas`, `facturas_pendientes`, `facturas_del_mes`, `buscar_producto`, `documentos_de_mascota`, `correos_nuevos`, `mascotas_del_cliente`, `leer_pdf_recibido`.

**Propuesta** (esperan ✅): `proponer_factura`, `proponer_pago`, `proponer_envio_documentos`, `proponer_respuesta_correo`, `proponer_guardar_documento`.

**Actúa sola:** `marcar_urgente`. No le escribe a nadie; solo cambia el estado del correo y avisa a la Dra.

## Formato de los documentos

El mismo del portal real: `Mascota | Documento | Empresa | AAAA-MM-DD.pdf` en `Mascota/Medical Notes/` o `Mascota/Invoices/`. La fecha es la de la consulta. En Supabase Storage la clave del archivo no lleva «|» ni tildes (`mascota-1/informe_medico/2026-11-20-xxxx.pdf`); el nombre legible va en la tabla `documentos`.

## Límites conocidos (v1)

- La memoria de conversación y la cola de aprobaciones viven en memoria: al reiniciar el bot se pierden las propuestas sin aprobar.
- «Ajustar la factura» crea una factura nueva a partir de la última; no edita una factura existente en QuickBooks.
- La capa gratuita de Gemini tiene un límite de pedidos por minuto. El evaluador espera unos segundos entre casos (`--pausa`).
