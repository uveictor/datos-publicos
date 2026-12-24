"""Punto de entrada a Eurostat: buscar y abrir tablas."""
import re
from functools import partial
from pathlib import Path

import pandas as pd

from ..comun.filtros import es_lista
from ..comun.resultados import Resultados
from ..comun.texto import Buscador, normalizar, palabras
from ..comun.varias import una_o_varias
from .api import API
from .tabla import Tabla

TRADUCCIONES = Path(__file__).parent / "traducciones.csv"


class Eurostat:
    def __init__(self, http=None):
        self._api = API(http)
        self._tablas = None
        self._buscador = None

    def info(self):
        """Qué usar en cada caso. En Eurostat todo son tablas."""
        return pd.DataFrame([
            ("No sé dónde está el dato", "buscar", 'eurostat.buscar("paro por edad")'),
            ("Quiero ver los temas que hay", "temas", "eurostat.temas()"),
            ("Quiero las tablas de un tema", "tablas",
             'eurostat.tablas(tema="Unemployment")'),
            ("Tengo el código de una tabla o su dirección", "abrir",
             'eurostat.abrir("une_rt_a")'),
            ("Quiero saber qué contiene una tabla", "info",
             'eurostat.tabla("une_rt_a").info()'),
            ("Quiero descargarla", "datos",
             'eurostat.tabla("une_rt_a").datos({"geo": "Spain"})'),
            ("Quiero solo regiones o solo países", "nivel",
             'eurostat.tabla("demo_r_d2jan").datos(nivel="nuts2")'),
            ("Quiero varias tablas", "una lista",
             'eurostat.tabla(["une_rt_a", "une_rt_q"])'),
        ], columns=["situacion", "usa", "ejemplo"])

    def temas(self, contiene=""):
        """Los temas de Eurostat y cuántas tablas tiene cada uno."""
        temas = self.tablas().groupby("tema", sort=False).size().reset_index(name="tablas")
        return temas[_contiene(temas["tema"], contiene)].reset_index(drop=True)

    def tablas(self, contiene="", tema=""):
        """Todas las tablas de Eurostat. Los nombres solo están en inglés."""
        if self._tablas is None:
            self._tablas = _ordenar_indice(self._api.indice())
        coincide = (_contiene(self._tablas["nombre"], contiene)
                    & _contiene(self._tablas["tema"], tema))
        return self._tablas[coincide].reset_index(drop=True)

    def tabla(self, id):
        """Abre una tabla por su código: eurostat.tabla("une_rt_a")

        Con una lista de códigos, se abren juntas.
        """
        return una_o_varias(id, self._abrir_tabla, "tabla")

    def abrir(self, que):
        """Abre una tabla por su código o por su dirección en la web de Eurostat."""
        if es_lista(que):
            return self.tabla([_codigo(id) for id in que])
        return self.tabla(_codigo(que))

    def _abrir_tabla(self, id):
        tablas = self.tablas()
        nombre = tablas.loc[tablas["id"] == id.lower(), "nombre"]
        if nombre.empty:
            raise ValueError(f"Eurostat no tiene la tabla «{id}». "
                             f'Prueba con eurostat.buscar("{id}").')
        return Tabla(id, self._api, nombre.iloc[0])

    def buscar(self, frase, maximo=10):
        """Busca tablas con palabras corrientes, en español o en inglés.

        r = eurostat.buscar("paro por edad")
        r[1]       # la tabla del resultado 1
        """
        tablas = self.tablas()
        if self._buscador is None:
            self._buscador = Buscador(tablas["nombre"] + " " + tablas["tema"])
        tablas["puntos"] = self._buscador.puntuar(_traducir(frase))
        # A igual puntuación, primero el título más corto, que es el más general
        tablas["largo"] = tablas["nombre"].str.len()
        tablas = tablas[tablas["puntos"] > 0].sort_values(
            ["puntos", "largo"], ascending=[False, True]).head(maximo)
        return Resultados(
            [(t.nombre, t.tema, f"{t.desde}-{t.hasta}", f'eurostat.tabla("{t.id}")')
             for t in tablas.itertuples()],
            ["nombre", "de", "periodo", "abrir"],
            [partial(self.tabla, id) for id in tablas["id"]],
            "Prueba con otras palabras, o en inglés.")


def _ordenar_indice(indice):
    """El índice es un árbol de carpetas marcado con espacios. El tema es la carpeta."""
    filas, carpetas = {}, {}
    for titulo, id, tipo, desde, hasta, datos, actualizada in zip(
            indice["title"], indice["code"], indice["type"], indice["data start"],
            indice["data end"], indice["values"], indice["last update of data"]):
        nivel = len(titulo) - len(titulo.lstrip())
        if tipo == "folder":
            carpetas[nivel] = titulo.strip()
        else:
            tema = carpetas[max(n for n in carpetas if n < nivel)]
            # Una tabla puede estar en varias carpetas: vale la primera
            filas.setdefault(id, (id, titulo.strip(), tema, desde.strip(), hasta.strip(),
                                  int(datos), actualizada.strip()))
    return pd.DataFrame(filas.values(),
                        columns=["id", "nombre", "tema", "desde", "hasta", "datos", "actualizada"])


def _contiene(textos, buscado):
    return textos.map(normalizar).str.contains(normalizar(buscado), regex=False)


def _codigo(texto):
    """'https://ec.europa.eu/eurostat/databrowser/view/une_rt_a/default/table' -> 'une_rt_a'"""
    en_direccion = re.search(r"/(?:view|product|data)/([a-z]\w+)", texto, re.IGNORECASE)
    if en_direccion:
        return en_direccion[1]
    if "/" in texto:
        raise ValueError("Esa dirección no es la de una tabla de Eurostat. Las de tablas "
                         "llevan «/databrowser/view/» y el código de la tabla.")
    return texto


def _traducir(frase):
    """Cambia al inglés las palabras españolas que están en traducciones.csv."""
    filas = pd.read_csv(TRADUCCIONES)
    ingles = {tuple(palabras(e)): i for e, i in zip(filas["espanol"], filas["ingles"])}
    return " ".join(ingles.get(tuple(palabras(p)), p) for p in re.findall(r"\w+", frase))
