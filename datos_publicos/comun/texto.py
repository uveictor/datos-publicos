"""Comparación y búsqueda de textos en español. Sirve para cualquier fuente."""
import difflib
import math
import re
import unicodedata
from collections import Counter

# Palabras que no ayudan a distinguir una estadística de otra
VACIAS = set(
    "a al algun con como cada cual cuales cuando cuanta cuantas cuanto cuantos de del desde donde "
    "el en entre es esta estan existe gente ha han hasta hay la las lo los mas me "
    "media medio mi muy no o para por que quiero saber se segun "
    "ser sin sobre son su sus serie series tiene tienen un una y e "
    "dato datos encuesta espana estadistica estadisticas indicador indicadores".split()
)


def normalizar(texto):
    """'Población Activa ' -> 'poblacion activa'"""
    sin_tildes = unicodedata.normalize("NFD", str(texto).lower())
    sin_tildes = "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")
    return " ".join(sin_tildes.split())


def palabras(texto):
    """Palabras útiles de un texto, sin plurales ni terminación de género."""
    todas = re.findall(r"[a-z0-9]+", normalizar(texto))
    return [_raiz(p) for p in todas if p not in VACIAS]


def _raiz(palabra):
    if len(palabra) <= 3 or palabra.isdigit():
        return palabra
    return re.sub(r"(es|as|os|s|a|o|e)$", "", palabra)


def parecidos(texto, opciones, maximo=10):
    """Opciones que contienen el texto o que se escriben casi igual."""
    buscado = normalizar(texto)
    contienen = [o for o in opciones if buscado in normalizar(o)]
    if contienen:
        return contienen[:maximo]
    originales = {normalizar(o): o for o in opciones}
    return [originales[c] for c in difflib.get_close_matches(buscado, originales, n=maximo)]


class Buscador:
    """Puntúa textos según lo que se parecen a una frase."""

    def __init__(self, textos):
        self.textos = [set(palabras(texto)) for texto in textos]
        self.frecuencia = Counter(p for texto in self.textos for p in texto)

    def puntuar(self, frase):
        """Un número por elemento: 0 si no se parece en nada."""
        buscadas = {self._corregir(p) for p in palabras(frase)}
        # Una palabra rara ('hipoteca') dice más que una común ('indice')
        valor = {p: math.log(1 + len(self.textos) / self.frecuencia[p])
                 for p in buscadas if p in self.frecuencia}
        return [sum(valor[p] for p in valor if p in texto) for texto in self.textos]

    def _corregir(self, palabra):
        """Cambia una palabra desconocida por la conocida más parecida."""
        if palabra in self.frecuencia or len(palabra) < 5:
            return palabra
        parecidas = difflib.get_close_matches(palabra, self.frecuencia, n=1, cutoff=0.8)
        return parecidas[0] if parecidas else palabra
