"""Punto de entrada al Ministerio de Vivienda: precios, alquiler, compraventas y obra nueva."""
from functools import partial
from pathlib import Path

import pandas as pd

from ..comun.resultados import Resultados
from ..comun.texto import Buscador
from ..comun.varias import una_o_varias
from .api import API
from .tabla import Tabla

TABLAS = Path(__file__).parent / "tablas.csv"


class MinisterioVivienda:
    def __init__(self, http=None):
        self._api = API(http)
        self._tablas = pd.read_csv(TABLAS, dtype=str)

    def info(self):
        """Qué se puede hacer."""
        return pd.DataFrame([
            ("Ver todo lo que hay", "tablas", "vivienda.tablas()"),
            ("No sé cómo se llama", "buscar", 'vivienda.buscar("alquiler por municipios")'),
            ("Sé qué tabla es", "tabla", 'vivienda.tabla("VDP006")'),
        ], columns=["situacion", "usa", "ejemplo"])

    def tablas(self):
        """Las siete que publica, con lo que mide cada una."""
        return self._tablas.copy()

    def tabla(self, id):
        """Abre una tabla. Con una lista, varias."""
        return una_o_varias(id, self._abrir_tabla, "tabla")

    abrir = tabla   # como en las demás fuentes

    def buscar(self, frase, maximo=10):
        """Busca con palabras corrientes. r[1] abre el primer resultado."""
        tablas = self._tablas
        textos = tablas["nombre"] + " " + tablas["detalle"] + " " + tablas["territorio"]
        tablas = tablas.assign(puntos=Buscador(textos).puntuar(frase))
        tablas = tablas[tablas["puntos"] > 0].nlargest(maximo, "puntos")
        return Resultados(
            [(t.nombre, t.territorio, t.frecuencia, f'vivienda.tabla("{t.id}")')
             for t in tablas.itertuples()],
            ["nombre", "territorio", "frecuencia", "abrir"],
            [partial(self.tabla, id) for id in tablas["id"]],
            "Son pocas tablas: míralas todas con vivienda.tablas().")

    def _abrir_tabla(self, id):
        ficha = self._tablas[self._tablas["id"] == str(id).strip().upper()]
        if ficha.empty:
            raise ValueError(f"El Ministerio de Vivienda no tiene la tabla «{id}». "
                             f"Hay: {', '.join(self._tablas['id'])}.")
        return Tabla(ficha.iloc[0], self._api)
