import pytest

from vetagent.aprobaciones import Cola, ErrorNegocio


def _cola(registro):
    def ejecutar(datos):
        registro.append(datos)
        return "hecho"

    def fallar(datos):
        raise RuntimeError("QuickBooks no respondió")

    return Cola({"factura": ejecutar, "pago": fallar})


def test_se_ejecuta_una_sola_vez_y_solo_desde_su_chat():
    registro = []
    cola = _cola(registro)
    a = cola.proponer(1, "factura", "resumen", {"x": 1})
    with pytest.raises(ErrorNegocio):
        cola.aprobar(a.id, chat_id=2)
    assert cola.aprobar(a.id, 1).estado == "hecha"
    with pytest.raises(ErrorNegocio, match="hecha"):
        cola.aprobar(a.id, 1)
    assert registro == [{"x": 1}]


def test_una_propuesta_nueva_reemplaza_la_anterior():
    cola = _cola([])
    vieja = cola.proponer(1, "factura", "v1", {}, clave="factura:3")
    nueva = cola.proponer(1, "factura", "v2", {}, clave="factura:3")
    assert vieja.estado == "reemplazada"
    assert cola.sin_mostrar(1) == [nueva]
    assert cola.sin_mostrar(1) == []


def test_rechazar_y_fallar():
    cola = _cola([])
    a = cola.proponer(1, "factura", "r", {})
    assert cola.rechazar(a.id, 1).estado == "rechazada"
    b = cola.proponer(1, "pago", "r", {})
    hecho = cola.aprobar(b.id, 1)
    assert hecho.estado == "fallo" and "no respondió" in hecho.resultado
