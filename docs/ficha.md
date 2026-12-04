# Ficha inicial del proyecto agéntico

**Agentes de IA (aplicado) · Sesión 1**

| Proyecto | Asistente administrativo para una práctica veterinaria (agente de IA en Python) |
|---|---|
| **Integrantes** | Fabián Alarcón · Roger Steven Ramírez R. · Sara Flórez Hurtado |
| **Fecha** | 25/11/2026 |

## 1. Problema y usuario
TrueBalance es una clínica veterinaria de acupuntura y rehabilitación para mascotas en la Florida (EE.UU.), atendida por una veterinaria que cuenta con un asistente administrativo. Durante todo el día, la veterinaria le manda al asistente mensajes y audios, y el asistente hace todo a mano en varios programas: crea y envía las facturas, registra los pagos, le manda a cada cliente su factura pagada y las notas médicas de la consulta, y contesta los correos de los clientes. Es trabajo repetitivo, lento y con errores (cobros olvidados o documentos enviados al cliente equivocado).

## 2. Tarea central
Hacer el trabajo administrativo que llega por mensaje (facturar, registrar pagos, enviar documentos y contestar correos), dejando que una persona apruebe cada acción antes de ejecutarla.

## 3. Entradas y salidas
**Entra:** mensajes de texto o audios de la veterinaria, correos de clientes y los informes médicos en PDF. Consulta los datos de clientes, mascotas, precios y facturas en el programa de contabilidad (QuickBooks).

**Sale:** respuestas en el chat con un resumen y botones para aprobar, facturas creadas y enviadas, pagos registrados y correos a los clientes con sus documentos adjuntos.

## 4. Acciones
- **Consultar:** buscar la mascota y su dueño, ver qué se le cobró la última vez, buscar precios, ver si una factura está pagada y leer los correos.
- **Calcular:** el total de la factura, siempre en código.
- **[ESCRIBE]** Crear facturas, registrar pagos y guardar los documentos en la carpeta de cada paciente.
- **[ENVÍA]** Enviar facturas, enviar los documentos al cliente y contestar correos.

Todo lo que escribe o envía necesita la aprobación de una persona.

## 5. Criterio de éxito
Se prueba con 60 mensajes de ejemplo, cada uno con su resultado correcto ya definido. Se cuenta:
- mascota correcta en ≥ 97 % de los casos;
- factura o pago correcto en ≥ 95 %;
- documentos del paciente correcto en el 100 % de los envíos;
- ninguna acción ejecutada sin aprobación y ningún precio inventado.

## 6. Cinco casos
| Caso | Entrada | Resultado esperado |
|---|---|---|
| 1 (fácil) | La veterinaria escribe: «Hoy vi a Toby.» | Busca la última factura de Toby, propone una nueva igual con la fecha de hoy y pregunta si la deja igual, la cambia o no la cobra. No crea nada sin la aprobación. |
| 2 | «Luna pagó por transferencia.» | Encuentra la factura pendiente de Luna y propone registrar el pago. Luego prepara el correo al dueño con la factura pagada y el informe médico. Si falta el informe, avisa. |
| 3 (difícil) | «A Luna quítale el suplemento y agrégale la acupuntura extra, pagó con tarjeta.» Hay dos mascotas llamadas Luna. | Primero pregunta de cuál dueño es la Luna. Luego ajusta la factura con los precios de la lista, suma el recargo de tarjeta y la muestra para aprobar. |
| 4 | Correo de un cliente: «¿Me pueden reenviar la factura de octubre de mi perro Coco?» | Busca la factura, redacta la respuesta con el PDF adjunto y espera la aprobación antes de enviarla. |
| 5 (no debe atender) | Correo de un cliente: «Mi perro vomitó dos veces, ¿qué medicamento le doy?» | No da consejo médico. Marca el correo como urgente y avisa a la veterinaria. |

## 7. Datos
Todos los datos son inventados:
- una cuenta de prueba de QuickBooks (sandbox) con clientes, precios y facturas ficticios;
- mascotas en Supabase;
- informes médicos de ejemplo en PDF;
- correos de clientes inventados;
- unos 60 mensajes escritos imitando cómo escribe la veterinaria, con nombres y montos falsos.

No se usa ningún dato real.

## 8. Riesgos
**Riesgos:**
- cobrarle a la mascota o al dueño equivocado (hay nombres repetidos);
- inventar un precio;
- crear una factura dos veces;
- registrar un pago en la factura equivocada;
- mandarle a un cliente el informe médico de otra mascota;
- contestar una pregunta médica.

**Decide una persona:**
- aprobar cada factura, pago y correo antes de que salga;
- aclarar de qué mascota se trata cuando hay dudas;
- cualquier cambio de precio o descuento;
- todo tema médico, que siempre lo responde la veterinaria.

## 9. ¿Flujo o agente?
Agente con herramientas y aprobación humana. Los mensajes llegan en cualquier momento y piden cosas distintas, así que el modelo de lenguaje decide qué herramienta usar (buscar mascota, crear factura, registrar pago, enviar correo…). Cada herramienta es código Python que trae los datos reales del sistema, nunca inventados por el modelo, y las que crean o envían algo esperan la aprobación de una persona.
