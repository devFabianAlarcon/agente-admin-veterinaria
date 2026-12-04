import pytest

from vetagent.aprobaciones import ErrorNegocio
from vetagent.servicios import ItemPedido, es_tema_medico

from .conftest import mascota


def test_dos_lunas_y_errores_de_dedo(s):
    assert {m.nombre_completo for m in s.buscar_mascotas("Luna")} == {"Luna Pérez", "Luna Rojas"}
    assert mascota(s, "Luna Pérez").dueno.nombre == "Andrés"
    assert mascota(s, "Tobi").nombre == "Toby"
    assert mascota(s, "Maxi").nombre == "Max"  # sobrenombre
    assert s.buscar_mascotas("Firulais") == []


def test_dueno_con_dos_mascotas_el_memo_decide(s):
    luna = mascota(s, "Luna Pérez")
    assert {f.memo for f in s.facturas_de_mascota(luna)} == {"Luna Pérez"}


def test_hoy_vi_a_toby_copia_la_ultima_con_fecha_de_hoy(s):
    b = s.borrador_factura(mascota(s, "Toby").id, usar_ultima=True, agregar=[], quitar=[], tarjeta=False)
    assert b.fecha == "2026-12-04"
    assert [(l.nombre, l.precio) for l, _ in b.lineas] == [("Acupuntura (60 min)", 120.0), ("Láser terapéutico", 45.0)]
    assert b.total == 165.0 and b.advertencias == []


def test_caso_dificil_quitar_agregar_y_tarjeta(s):
    luna = mascota(s, "Luna Pérez")
    b = s.borrador_factura(luna.id, True, [ItemPedido("acupuntura extra")], ["suplemento"], tarjeta=True)
    nombres = [l.nombre for l, _ in b.lineas]
    assert nombres == ["Acupuntura (60 min)", "Acupuntura extra (30 min)", "Cards Transaction Fee (2.99% per transaction)"]
    assert b.subtotal == 180.0 and b.recargo == 5.38 and b.total == 185.38
    assert b.lineas[1][1] == "lista de precios"


def test_precio_ultimo_cobrado_y_precio_dicho(s):
    toby = mascota(s, "Toby")
    b = s.borrador_factura(toby.id, False, [ItemPedido("acupuntura"), ItemPedido("laser", 2, 40)], [], False)
    assert [(l.precio, o) for l, o in b.lineas] == [(120.0, "último cobrado, 2026-11-20"), (40.0, "precio que dijo la Dra.")]


def test_nada_inventado(s):
    toby = mascota(s, "Toby")
    with pytest.raises(ErrorNegocio, match="lista de precios"):
        s.borrador_factura(toby.id, False, [ItemPedido("masaje con piedras")], [], False)
    with pytest.raises(ErrorNegocio, match="no tiene"):
        s.borrador_factura(toby.id, True, [], ["hidroterapia"], False)


def test_aviso_de_factura_del_mismo_dia(s):
    b = s.borrador_factura(mascota(s, "Toby").id, True, [], [], False, fecha="2026-11-20")
    assert "Ya hay una factura" in b.advertencias[0]


def test_pago_y_envio(s, cartero):
    luna = mascota(s, "Luna Pérez")
    resumen, datos = s.preparar_pago(luna.id, "Transferencia")
    assert "158.00" in resumen
    with pytest.raises(ErrorNegocio, match="no está pagada"):
        s.preparar_envio(datos["factura_id"], pago_pendiente=False)
    resumen_envio, datos_envio = s.preparar_envio(datos["factura_id"], pago_pendiente=True)
    assert "informe médico" in resumen_envio and "Falta" not in resumen_envio
    with pytest.raises(ErrorNegocio, match="aprueba primero el pago"):
        s.ejecutar_envio(datos_envio)
    assert "registrado" in s.ejecutar_pago(datos)
    assert "ya estaba pagada" in s.ejecutar_pago(datos)  # un segundo pago no se registra
    s.ejecutar_envio(datos_envio)
    [correo] = cartero.enviados
    assert correo.para == "andres.perez@ejemplo.com"
    assert [a.nombre for a in correo.adjuntos] == ["Luna Pérez | Invoice | TrueBalance | 2026-11-28.pdf",
                                                    "Luna Pérez | Medical Notes | TrueBalance | 2026-11-28.pdf"]
    assert any(d.tipo == "factura" for d in s.docs.de_mascota(luna.id))  # quedó archivada


def test_avisa_si_falta_el_informe(s):
    max_ = mascota(s, "Max")
    _, datos = s.preparar_pago(max_.id, "efectivo")
    resumen, _ = s.preparar_envio(datos["factura_id"], pago_pendiente=True)
    assert "Falta el informe médico de Max" in resumen


def test_varias_pendientes_pregunta(s):
    luna = mascota(s, "Luna Pérez")
    s.ejecutar_factura(s.datos_factura(s.borrador_factura(luna.id, True, [], [], False)))
    with pytest.raises(ErrorNegocio, match="varias pendientes"):
        s.preparar_pago(luna.id, "zelle")


def test_crear_factura_dos_veces_no_duplica(s):
    datos = s.datos_factura(s.borrador_factura(mascota(s, "Toby").id, True, [], [], False))
    assert "creada" in s.ejecutar_factura(datos)
    assert "Ya existía" in s.ejecutar_factura(datos)


def test_correos(s, cartero):
    assert es_tema_medico("Mi perro vomitó dos veces, ¿qué medicamento le doy?")
    assert not es_tema_medico("¿A qué hora abren el sábado?")
    with pytest.raises(ErrorNegocio, match="médico"):
        s.preparar_respuesta(2, "Dele un antiácido", None)
    otra = s.facturas_de_mascota(mascota(s, "Toby"))[0]
    with pytest.raises(ErrorNegocio, match="otro cliente"):
        s.preparar_respuesta(1, "Adjunto la factura", otra.id)
    coco = mascota(s, "Coco")
    [octubre] = s.facturas_del_mes(coco, 2026, 10)
    _, datos = s.preparar_respuesta(1, "Hola Sofía, adjuntamos la factura de octubre.", octubre.id)
    s.ejecutar_respuesta(datos)
    assert cartero.enviados[0].adjuntos[0].nombre == "Coco Martínez | Invoice | TrueBalance | 2026-10-14.pdf"
    assert s.correo(1).estado == "respondido"
    assert "urgente" in s.marcar_urgente(2, "pregunta por medicamento").lower()


def test_documento_recibido_no_se_repite(s):
    from vetagent.servicios import ArchivoRecibido

    toby = mascota(s, "Toby")
    s.archivos["a1"] = ArchivoRecibido("informe.pdf", b"%PDF-1.4")
    with pytest.raises(ErrorNegocio, match="ya tiene"):
        s.preparar_guardado(toby.id, "a1", "informe_medico", "2026-11-20")
    _, datos = s.preparar_guardado(toby.id, "a1", "informe_medico", "2026-12-04")
    assert "Toby Gómez/Medical Notes/Toby Gómez | Medical Notes | TrueBalance | 2026-12-04.pdf" in s.ejecutar_guardado(datos)
