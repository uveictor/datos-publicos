"""Los datos de todas las fuentes, ordenados por tema de estudio.

La lista está en temas.csv y se ha elegido a mano. Para añadir un dato o un tema basta con una
línea más: 'abre' es el método de la fuente que lo abre, e 'id' lo que se le pasa.
"""
from functools import partial
from pathlib import Path

import pandas as pd

from ..banco_espana import BancoEspana
from ..comun.resultados import Resultados
from ..comun.texto import normalizar
from ..eurostat import Eurostat
from ..ine import INE
from ..inundaciones import Inundaciones
from ..ministerio_vivienda import MinisterioVivienda
from ..seguridad_social import SeguridadSocial
from ..sepe import SEPE

FUENTES = {"INE": INE, "Banco de España": BancoEspana, "Eurostat": Eurostat,
           "MITECO": Inundaciones, "Ministerio de Vivienda": MinisterioVivienda,
           "SEPE": SEPE, "Seguridad Social": SeguridadSocial}
LISTA = Path(__file__).parent / "temas.csv"


class Temas:
    def __init__(self, http=None):
        self._http = http
        self._lista = pd.read_csv(LISTA, dtype=str)

    def info(self):
        """Qué temas hay, y cuántos datos de cada fuente."""
        cuenta = pd.crosstab(self._lista["tema"], self._lista["fuente"])
        cuenta["ejemplo"] = [f'temas.ver("{tema}")' for tema in cuenta.index]
        return cuenta.rename_axis(columns=None).reset_index()

    def ver(self, tema):
        """Los datos de un tema, numerados. temas.ver("vivienda")[1] abre el primero."""
        datos = self._lista[self._lista["tema"] == normalizar(tema)]
        if datos.empty:
            raise ValueError(f"No hay tema «{tema}». Hay: "
                             f"{', '.join(self._lista['tema'].unique())}.")
        datos = datos.drop(columns="tema")
        return Resultados(datos.values.tolist(), datos.columns,
                          [partial(self._abrir, dato) for dato in datos.itertuples()], "")

    def _abrir(self, dato):
        fuente = FUENTES[dato.fuente](self._http)
        return getattr(fuente, dato.abre)(int(dato.id) if dato.id.isdigit() else dato.id)
