"""Comparar nombres como los escribe una persona: sin tildes, sin mayúsculas y con errores de dedo."""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher


def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", sin_tildes.lower())).strip()


def distancia(a: str, b: str) -> int:
    """Letras que hay que cambiar, agregar o quitar para pasar de a a b (Levenshtein)."""
    previa = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        actual = [i]
        for j, cb in enumerate(b, 1):
            actual.append(min(previa[j] + 1, actual[j - 1] + 1, previa[j - 1] + (ca != cb)))
        previa = actual
    return previa[-1]


def parecidos(a: str, b: str) -> bool:
    """«Tobi» ≈ «Toby», «Lunna» ≈ «Luna». Nombres de 3 letras o menos solo si son iguales."""
    a, b = normalizar(a), normalizar(b)
    if a == b:
        return True
    if min(len(a), len(b)) <= 3:
        return False
    if max(len(a), len(b)) <= 7:
        return distancia(a, b) <= 1
    return SequenceMatcher(None, a, b).ratio() >= 0.85


def coincidencia(buscado: str, candidato: str) -> int:
    """2 = exacto o el candidato empieza con lo buscado («Luna» con «Luna Pérez»), 1 = parecido, 0 = no.
    «Luna Pérez» NO coincide con «Luna Rojas»: lo buscado más largo tiene que estar completo en el candidato."""
    b, c = normalizar(buscado), normalizar(candidato)
    if not b or not c:
        return 0
    if b == c or c.startswith(b + " "):
        return 2
    if len(b.split()) > len(c.split()):
        return 0
    primera = c.split(" ")[0]
    if parecidos(b, c) or parecidos(b, primera) or parecidos(b.split(" ")[0], primera):
        return 1
    return 0
