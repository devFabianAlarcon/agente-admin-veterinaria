from vetagent.dinero import recargo_tarjeta, redondear
from vetagent.nombres import coincidencia, normalizar


def test_recargo_redondea_como_el_portal():
    assert recargo_tarjeta(388, 0.0299) == 11.60
    assert recargo_tarjeta(350, 0.0299) == 10.47  # round() de Python daría 10.46
    assert redondear(0.125) == 0.13


def test_nombres():
    assert normalizar("  Sofía   MARTÍNEZ ") == "sofia martinez"
    assert coincidencia("Luna", "Luna Pérez") == 2
    assert coincidencia("Tobi", "Toby Gómez") == 1
    assert coincidencia("Max", "Mia") == 0
