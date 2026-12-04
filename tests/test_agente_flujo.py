"""El cableado completo del agente con un modelo falso que pide herramientas: sin Gemini y sin costo."""
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from vetagent.agente import preguntar, ultima_respuesta
from vetagent.config import Config
from vetagent.fabrica import construir


class ModeloFalso(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def _llamada(nombre, args, i):
    return AIMessage("", tool_calls=[{"name": nombre, "args": args, "id": f"t{i}", "type": "tool_call"}])


def test_hoy_vi_a_toby_propone_y_no_crea_nada_hasta_aprobar(s):
    guion = iter([
        _llamada("buscar_mascota", {"nombre": "Toby"}, 1),
        _llamada("proponer_factura", {"mascota_id": 1, "usar_ultima_factura": True}, 2),
        AIMessage("Preparé la factura de Toby igual a la última. ¿La dejo así, la cambio o no la cobro?"),
    ])
    app = construir(Config(), llm=ModeloFalso(messages=guion), servicios=s)
    antes = len(s.conta.facturas_de_cliente("C1"))

    resultado = preguntar(app.agente, 42, "Hoy vi a Toby")

    assert "¿La dejo así" in ultima_respuesta(resultado)
    [propuesta] = app.cola.sin_mostrar(42)
    assert propuesta.tipo == "factura" and "Total: $165.00" in propuesta.resumen
    assert len(s.conta.facturas_de_cliente("C1")) == antes  # nada creado sin aprobación
    assert app.cola.aprobar(propuesta.id, 42).estado == "hecha"
    assert len(s.conta.facturas_de_cliente("C1")) == antes + 1


def test_luna_ambigua_devuelve_las_dos_para_preguntar(s):
    guion = iter([_llamada("buscar_mascota", {"nombre": "Luna"}, 1), AIMessage("¿Cuál Luna: la de Andrés Pérez o la de Camila Rojas?")])
    app = construir(Config(), llm=ModeloFalso(messages=guion), servicios=s)
    resultado = preguntar(app.agente, 7, "Luna pagó con tarjeta")
    respuesta_herramienta = [m for m in resultado["messages"] if m.type == "tool"][0].text
    assert respuesta_herramienta.startswith("VARIAS") and "Luna Rojas" in respuesta_herramienta
    assert app.cola.sin_mostrar(7) == []


def test_un_error_de_negocio_vuelve_al_modelo_como_texto(s):
    guion = iter([_llamada("proponer_pago", {"mascota_id": 1, "metodo": "bitcoin"}, 1), AIMessage("Ese método no existe.")])
    app = construir(Config(), llm=ModeloFalso(messages=guion), servicios=s)
    resultado = preguntar(app.agente, 9, "Toby pagó con bitcoin")
    assert [m for m in resultado["messages"] if m.type == "tool"][0].text.startswith("ERROR: Método de pago desconocido")
