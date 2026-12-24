"""Punto de entrada al SEPE: el paro registrado y los contratos."""
from functools import partial

import pandas as pd

from ..comun.resultados import Resultados
from ..comun.texto import Buscador
from ..comun.varias import una_o_varias
from .api import API
from .tabla import NOMBRES, Tabla

# Otras formas de llamarlos, para buscar()
PALABRAS = {"paro": "parados desempleo demandantes sin trabajo sexo edad sector mensual",
            "contratos": "contratación indefinidos temporales fijos trabajo sexo sector mensual"}


class SEPE:
    def __init__(self, http=None):
        self._api = API(http)

    def info(self):
        """Qué se puede hacer."""
        return pd.DataFrame([
            ("El paro registrado de un municipio", "tabla",
             'sepe.tabla("paro").datos({"Municipio": "Getafe"})'),
            ("Los contratos que se firman", "tabla",
             'sepe.tabla("contratos").datos({"Municipio": "Getafe"})'),
            ("Qué variables tienen", "info", 'sepe.tabla("paro").info()'),
        ], columns=["situacion", "usa", "ejemplo"])

    def tabla(self, id):
        """Abre "paro" o "contratos". Con una lista, las dos."""
        return una_o_varias(id, self._abrir_tabla, "tabla")

    abrir = tabla   # como en las demás fuentes

    def buscar(self, frase, maximo=10):
        """Busca con palabras corrientes. r[1] abre el primer resultado."""
        textos = [f"{nombre} {PALABRAS[id]}" for id, nombre in NOMBRES.items()]
        puntos = dict(zip(NOMBRES, Buscador(textos).puntuar(frase)))
        ids = sorted((id for id in NOMBRES if puntos[id] > 0), key=puntos.get, reverse=True)
        ids = ids[:maximo]
        return Resultados([(NOMBRES[id], f'sepe.tabla("{id}")') for id in ids],
                          ["nombre", "abrir"], [partial(self.tabla, id) for id in ids],
                          'Solo hay dos tablas: "paro" y "contratos".')

    def _abrir_tabla(self, id):
        id = str(id).strip().lower()
        if id not in NOMBRES:
            raise ValueError(f"El SEPE no tiene la tabla «{id}». Hay: {', '.join(NOMBRES)}.")
        return Tabla(id, self._api)
