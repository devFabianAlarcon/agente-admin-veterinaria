from datetime import date

import pytest

from vetagent.adaptadores.memoria import CarteroArchivo
from vetagent.config import Config
from vetagent.fabrica import cola_para, servicios_demo

HOY = date(2026, 12, 4)


@pytest.fixture
def cartero():
    return CarteroArchivo(None)


@pytest.fixture
def s(cartero):
    return servicios_demo(Config(), cartero=cartero, hoy=lambda: HOY)


@pytest.fixture
def cola(s):
    return cola_para(s)


def mascota(s, nombre):
    [m] = s.buscar_mascotas(nombre)
    return m
