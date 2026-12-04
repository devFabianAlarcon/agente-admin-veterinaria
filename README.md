# Asistente administrativo para una práctica veterinaria

Proyecto del curso **Agentes de IA (aplicado)**. Un agente en Python con **LangChain + Gemini** que hace el trabajo administrativo que la veterinaria pide por **Telegram**: facturar, registrar pagos, enviar documentos a los clientes, guardar PDFs en la carpeta de cada paciente y atender los correos. **Nada que escriba o envíe se ejecuta sin que una persona lo apruebe con un botón.**

Todo es gratis: la capa gratuita de Gemini, Telegram, el sandbox de QuickBooks y el plan gratuito de Supabase. **Todos los datos son inventados** (ver [`src/vetagent/semilla.py`](src/vetagent/semilla.py)).

- Ficha del proyecto: [`docs/ficha.md`](docs/ficha.md)
- Diseño y reglas: [`docs/diseno.md`](docs/diseno.md)

## Cómo funciona

```
Telegram (texto, audio, PDF)
        │
        ▼
   Agente LangChain (create_agent + Gemini, memoria por chat)
        │  decide qué herramienta usar
        ▼
 Herramientas ── consulta ──► mascotas (Supabase) · facturas y precios (QuickBooks sandbox) · documentos · correos
        │
        └── proponer_* ──► Cola de aprobaciones ──► botones ✅ / ❌ en Telegram
                                     │ solo al aprobar, una vez
                                     ▼
                     crea la factura · registra el pago · envía el correo · guarda el PDF
```

- El **modelo** decide qué hacer y redacta; **el código** busca los datos, calcula los totales y ejecuta.
- Las herramientas que escriben o envían solo **proponen**. La ejecución la hace la cola al aprobar, sin pasar por el modelo.
- Los totales, el recargo de tarjeta y los precios salen del código y de QuickBooks; el modelo no puede inventar un precio.
- Hay guardas en código: una mascota ambigua obliga a preguntar, un correo médico no se puede responder (solo marcar urgente), nunca se adjunta la factura de otro cliente y una factura igual no se crea dos veces.

## Empezar en 5 minutos (modo demo)

El modo demo usa los datos inventados en memoria: no hace falta Supabase ni QuickBooks.

```bash
python3 -m venv .venv && source .venv/bin/activate     # Python 3.11 o superior (probado con 3.13)
pip install -r requirements.txt && pip install -e .
cp .env.example .env
```

En `.env`:

1. `GOOGLE_API_KEY`: créala gratis en https://aistudio.google.com/apikey.
2. `TELEGRAM_BOT_TOKEN`: en Telegram, habla con **@BotFather** → `/newbot` → copia el token.
3. Corre el bot: `python -m vetagent.bot`.
4. Escríbele al bot: te responde con tu ID de Telegram. Ponlo en `TELEGRAM_USUARIOS_PERMITIDOS` y reinicia el bot.

Sin Telegram también se puede probar en la terminal: `python scripts/consola.py`.

Prueba: «Hoy vi a Toby», «Luna pagó por transferencia» (pregunta cuál Luna), `/correos`, o manda un audio.

## Modo real: Supabase + sandbox de QuickBooks

1. **Supabase**: crea un proyecto gratis en https://supabase.com, abre SQL Editor y corre [`supabase/esquema.sql`](supabase/esquema.sql). En `.env` pon `SUPABASE_URL` y `SUPABASE_KEY`; usa la clave `service_role` (Project Settings → API) y nunca la publiques.
2. **QuickBooks sandbox**: en `.env` pon las claves de **Development** de la app de Intuit (`QBO_CLIENT_ID`, `QBO_CLIENT_SECRET`) y autoriza una vez:
   ```bash
   python scripts/qbo_autorizar.py      # abre el navegador; eliges la compañía de sandbox
   ```
3. **Siembra los datos inventados** en los dos: `python scripts/sembrar.py`.
4. `MODO=real` en `.env` y `python -m vetagent.bot`.

**Correos**: con `ENVIAR_CORREOS=0` (por defecto) no sale nada; cada correo queda en `salida_correos/`. Con `ENVIAR_CORREOS=1` salen por SMTP, pero **todos van a `CORREO_PRUEBA`**, porque los clientes son inventados.

## Pruebas y evaluación

```bash
pytest                                             # reglas de negocio, aprobaciones y el flujo del agente con un modelo falso (sin costo)
python evals/evaluar.py                            # los 13 casos con Gemini en vivo → evals/resultados/*.csv
python evals/evaluar.py --casos C03 --intentos 3   # consistencia (pass^k)
```

Los casos están en [`evals/casos.json`](evals/casos.json): los cinco de la ficha, cinco más y tres de robustez (entrada ambigua, premisa falsa y fuera de alcance). La tabla de resultados usa las columnas del curso.

## Estructura

| Ruta | Qué es |
|---|---|
| `src/vetagent/agente.py` | Instrucciones del sistema, `create_agent`, transcripción de audios y lectura de PDFs con Gemini |
| `src/vetagent/herramientas.py` | Las 15 herramientas: de consulta y de propuesta |
| `src/vetagent/servicios.py` | Reglas del negocio: búsqueda de mascotas, precios, borrador de factura, pagos, envíos, correos |
| `src/vetagent/aprobaciones.py` | La cola: propuestas, aprobación única, reemplazo de propuestas viejas |
| `src/vetagent/bot.py` | Telegram: texto, audio, PDF, botones, `/correos`, `/pendientes` |
| `src/vetagent/adaptadores/` | Memoria (demo y pruebas), QuickBooks sandbox, Supabase, SMTP |
| `src/vetagent/semilla.py` | Los datos inventados |
| `scripts/` | Autorizar el sandbox, sembrar datos y la consola |
| `evals/` | Casos y evaluador |
| `tests/` | Pruebas con pytest |

## Equipo

Fabián Alarcón · Roger Steven Ramírez R. · Sara Flórez Hurtado
