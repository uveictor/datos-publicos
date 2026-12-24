"""Punto de entrada al Banco de España: buscar y abrir series."""
import re
from functools import partial
from pathlib import Path

import pandas as pd

from ..comun.filtros import es_lista
from ..comun.resultados import Resultados
from ..comun.texto import Buscador, normalizar
from ..comun.varias import una_o_varias
from .api import API
from .serie import Cuadro, Serie

SINONIMOS = Path(__file__).parent / "sinonimos.csv"
SIGLAS = Path(__file__).parent / "siglas.csv"   # las que el Banco usa como nombre de un tema


class BancoEspana:
    def __init__(self, http=None):
        self._api = API(http)
        self._series = None
        self._buscador = None

    def info(self):
        """Qué usar en cada caso. En el Banco de España todo son series."""
        return pd.DataFrame([
            ("No sé dónde está el dato", "buscar", 'bde.buscar("euríbor a un año")'),
            ("Quiero ver los temas que hay", "temas", "bde.temas()"),
            ("Quiero las series de un tema", "series", 'bde.series(tema="Tipos de cambio")'),
            ("Tengo el identificador de una serie", "serie", 'bde.serie("D_1NBAF472")'),
            ("Quiero varias series", "una lista",
             'bde.serie(["D_1NBAF472", "D_1NBAE472"])'),
            ("Quiero un cuadro entero, con todas sus series", "tabla", 'bde.tabla("TC_1_1")'),
        ], columns=["situacion", "usa", "ejemplo"])

    def temas(self, contiene=""):
        """Los temas del Banco de España y cuántas series tiene cada uno."""
        temas = self.series().groupby("tema", sort=False).size().reset_index(name="series")
        temas = temas.sort_values("series", ascending=False)
        return temas[_contiene(temas["tema"], contiene)].reset_index(drop=True)

    def series(self, contiene="", tema=""):
        """Todas las series, o las que tienen un texto en el nombre."""
        catalogo = self._catalogo()
        coincide = _contiene(catalogo["nombre"], contiene) & _contiene(catalogo["tema"], tema)
        columnas = ["id", "nombre", "tema", "frecuencia", "unidad", "desde", "hasta", "tabla"]
        return catalogo.loc[coincide, columnas].reset_index(drop=True)

    def serie(self, id):
        """Abre una serie: bde.serie("D_1NBAF472"). Con una lista, se abren juntas."""
        return una_o_varias(id, self._abrir_serie, "serie_id")

    def tabla(self, id):
        """Abre un cuadro con todas sus series: bde.tabla("TC_1_1")

        El cuadro de cada serie está en la columna 'tabla' de bde.series().
        """
        return una_o_varias(id, self._abrir_cuadro, "tabla")

    def abrir(self, que):
        """Abre una serie o un cuadro sin tener que decir cuál de los dos es."""
        cuadros = set(self._leer_catalogo()["tabla"])
        ids = list(que) if es_lista(que) else [que]
        if all(str(id).upper() in cuadros for id in ids):
            return self.tabla(que)
        return self.serie(que)

    def buscar(self, frase, maximo=10):
        """Busca series con palabras corrientes.

        r = bde.buscar("euríbor a un año")
        r[1]       # la serie del resultado 1
        """
        series = self._catalogo()
        if self._buscador is None:
            self._buscador = Buscador(series["tema"] + " " + series["nombre"])
        series = series.assign(puntos=self._buscador.puntuar(_en_sus_palabras(frase)),
                               largo=series["nombre"].str.len())
        # Las que ya no se publican van detrás de las vigentes
        series.loc[~series["vigente"], "puntos"] *= 0.7
        # A igual puntuación, primero el nombre más corto, que es el más general
        series = series[series["puntos"] > 0].sort_values(
            ["puntos", "largo", "datos"], ascending=[False, True, False])
        # Algunas están repetidas con otro identificador. Se queda la que tiene más historia
        series = series.drop_duplicates(["nombre", "frecuencia"]).head(maximo)
        return Resultados(
            [(s.nombre, s.frecuencia, f"{s.desde} - {s.hasta}", f'bde.serie("{s.id}")')
             for s in series.itertuples()],
            ["nombre", "frecuencia", "periodo", "abrir"],
            [partial(self.serie, id) for id in series["id"]],
            "Prueba con otras palabras o mira bde.temas().")

    def _abrir_serie(self, id):
        catalogo = self._catalogo()
        ficha = catalogo[catalogo["id"] == str(id).strip()]
        if ficha.empty:
            raise ValueError(f"El Banco de España no tiene la serie «{id}». "
                             f'Prueba con bde.buscar("{id}").')
        return Serie(ficha.iloc[0].drop(["tema", "vigente"]), self._api)

    def _abrir_cuadro(self, id):
        catalogo = self._leer_catalogo()
        series = catalogo[catalogo["tabla"] == str(id).upper()].drop_duplicates("id")
        if series.empty:
            raise ValueError(f"El Banco de España no tiene el cuadro «{id}». "
                             "Están en la columna 'tabla' de bde.series().")
        return Cuadro(str(id).upper(), series.reset_index(drop=True), self._api)

    def _catalogo(self):
        """Una fila por serie, aunque esté en varios cuadros."""
        return self._leer_catalogo().drop_duplicates("id").reset_index(drop=True)

    def _leer_catalogo(self):
        if self._series is None:
            series = self._api.catalogo()
            siglas = pd.read_csv(SIGLAS, index_col="siglas")["nombre"]
            series["tema"] = series["nombre"].str.split(".").str[0].str.strip().replace(siglas)
            ultimo = series["hasta"].str[-4:].astype(int)
            series["vigente"] = ((ultimo >= ultimo.max() - 2)
                                 & ~series["nombre"].str.contains("discontinuada"))
            self._series = series
        return self._series


def _contiene(textos, buscado):
    return textos.map(normalizar).str.contains(normalizar(buscado), regex=False)


def _en_sus_palabras(frase):
    """Lo que se dice en la calle, como lo llama el Banco: «morosidad» son créditos dudosos."""
    frase = normalizar(frase)
    for dicho, en_el_banco in pd.read_csv(SINONIMOS).itertuples(index=False):
        frase = re.sub(rf"\b{normalizar(dicho)}\b", en_el_banco, frase)
    return frase
