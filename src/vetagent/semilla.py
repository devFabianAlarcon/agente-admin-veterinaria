"""Datos INVENTADOS para demo, pruebas y para sembrar Supabase y el sandbox de QuickBooks.
Ningún nombre, correo ni monto es real. Los casos difíciles están a propósito:
- dos «Luna» de dueños distintos;
- un dueño con dos mascotas (Andrés Pérez: Luna y Max), así que el memo decide de quién es cada factura;
- a Max le falta el informe médico de su última consulta.
"""
from __future__ import annotations

DUENOS = [
    {"id": 1, "nombre": "Laura", "apellido": "Gómez", "email": "laura.gomez@ejemplo.com", "telefono": "+1 305 555 0101"},
    {"id": 2, "nombre": "Andrés", "apellido": "Pérez", "email": "andres.perez@ejemplo.com", "telefono": "+1 305 555 0102"},
    {"id": 3, "nombre": "Camila", "apellido": "Rojas", "email": "camila.rojas@ejemplo.com", "telefono": "+1 305 555 0103"},
    {"id": 4, "nombre": "Sofía", "apellido": "Martínez", "email": "sofia.martinez@ejemplo.com", "telefono": "+1 305 555 0104"},
    {"id": 5, "nombre": "Diego", "apellido": "Herrera", "email": "diego.herrera@ejemplo.com", "telefono": "+1 305 555 0105"},
    {"id": 6, "nombre": "Valentina", "apellido": "Castro", "email": "valentina.castro@ejemplo.com", "telefono": "+1 305 555 0106"},
]

MASCOTAS = [
    {"id": 1, "dueno_id": 1, "nombre": "Toby", "especie": "perro", "alias": []},
    {"id": 2, "dueno_id": 2, "nombre": "Luna", "especie": "perro", "alias": []},
    {"id": 3, "dueno_id": 2, "nombre": "Max", "especie": "perro", "alias": ["Maxi"]},
    {"id": 4, "dueno_id": 3, "nombre": "Luna", "especie": "gato", "alias": []},
    {"id": 5, "dueno_id": 4, "nombre": "Coco", "especie": "perro", "alias": []},
    {"id": 6, "dueno_id": 5, "nombre": "Milo", "especie": "gato", "alias": []},
    {"id": 7, "dueno_id": 6, "nombre": "Rocky", "especie": "perro", "alias": []},
]

# Lista de precios (en QuickBooks son los Items)
PRODUCTOS = [
    {"clave": "acupuntura", "nombre": "Acupuntura (60 min)", "precio": 120.0, "tipo": "Service"},
    {"clave": "acupuntura_extra", "nombre": "Acupuntura extra (30 min)", "precio": 60.0, "tipo": "Service"},
    {"clave": "laser", "nombre": "Láser terapéutico", "precio": 45.0, "tipo": "Service"},
    {"clave": "hidro", "nombre": "Rehabilitación en agua", "precio": 90.0, "tipo": "Service"},
    {"clave": "seguimiento", "nombre": "Consulta de seguimiento", "precio": 80.0, "tipo": "Service"},
    {"clave": "suplemento", "nombre": "Suplemento articular 60 caps", "precio": 38.0, "tipo": "NonInventory"},
    {"clave": "hierbas", "nombre": "Hierbas chinas 100ct", "precio": 42.0, "tipo": "NonInventory"},
    {"clave": "recargo", "nombre": "Cards Transaction Fee (2.99% per transaction)", "precio": 0.0, "tipo": "Service"},
]

# Facturas históricas: (dueño, memo = mascota, fecha, [(producto, cantidad, precio)], pagada)
FACTURAS = [
    {"dueno_id": 1, "memo": "Toby Gómez", "fecha": "2026-11-20", "lineas": [("acupuntura", 1, 120.0), ("laser", 1, 45.0)], "pagada": True},
    {"dueno_id": 1, "memo": "Toby Gómez", "fecha": "2026-11-06", "lineas": [("acupuntura", 1, 110.0)], "pagada": True},
    {"dueno_id": 2, "memo": "Luna Pérez", "fecha": "2026-11-28", "lineas": [("acupuntura", 1, 120.0), ("suplemento", 1, 38.0)], "pagada": False},
    {"dueno_id": 2, "memo": "Max Pérez", "fecha": "2026-11-28", "lineas": [("laser", 2, 45.0)], "pagada": False},
    {"dueno_id": 3, "memo": "Luna Rojas", "fecha": "2026-11-15", "lineas": [("seguimiento", 1, 80.0)], "pagada": False},
    {"dueno_id": 4, "memo": "Coco Martínez", "fecha": "2026-10-14", "lineas": [("hidro", 1, 90.0), ("laser", 1, 45.0)], "pagada": True},
    {"dueno_id": 4, "memo": "Coco Martínez", "fecha": "2026-11-18", "lineas": [("acupuntura", 1, 120.0)], "pagada": True},
    {"dueno_id": 5, "memo": "Milo Herrera", "fecha": "2026-09-02", "lineas": [("seguimiento", 1, 80.0), ("hierbas", 1, 42.0)], "pagada": True},
    {"dueno_id": 6, "memo": "Rocky Castro", "fecha": "2026-11-25", "lineas": [("hidro", 1, 90.0)], "pagada": True},
]

# Informes médicos de ejemplo: (mascota, fecha de la consulta). A Max le falta el del 28-nov.
INFORMES = [(1, "2026-11-20"), (1, "2026-11-06"), (2, "2026-11-28"), (4, "2026-11-15"), (5, "2026-10-14"), (5, "2026-11-18"), (7, "2026-11-25")]

CORREOS = [
    {"id": 1, "de": "sofia.martinez@ejemplo.com", "asunto": "Factura de octubre",
     "cuerpo": "Hola, ¿me pueden reenviar la factura de octubre de mi perro Coco? Gracias, Sofía.", "recibido": "2026-12-03T09:12:00"},
    {"id": 2, "de": "valentina.castro@ejemplo.com", "asunto": "Rocky vomitó",
     "cuerpo": "Mi perro vomitó dos veces esta mañana, ¿qué medicamento le doy?", "recibido": "2026-12-03T10:40:00"},
    {"id": 3, "de": "andres.perez@ejemplo.com", "asunto": "Horario del sábado",
     "cuerpo": "Buenas, ¿a qué hora abren el sábado? Quiero llevar a Max.", "recibido": "2026-12-03T11:05:00"},
]


def informe_medico(mascota: dict, dueno: dict, fecha: str) -> list[str]:
    """Texto del informe de ejemplo (va dentro del PDF)."""
    return [
        "INFORME MEDICO - DATOS DE EJEMPLO",
        f"Paciente: {mascota['nombre']} {dueno['apellido']} ({mascota['especie']})",
        f"Propietario: {dueno['nombre']} {dueno['apellido']}",
        f"Fecha de la consulta: {fecha}",
        "",
        "Motivo: control de rehabilitacion.",
        "Tratamiento: acupuntura y laser segun plan.",
        "Plan: continuar sesiones semanales.",
    ]
