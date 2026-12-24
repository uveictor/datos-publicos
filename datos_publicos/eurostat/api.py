"""Llamadas a la API de Eurostat. Es el único sitio que conoce su dirección.

Referencia: https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access
"""
import io
import xml.etree.ElementTree as ET

import pandas as pd
from requests import HTTPError

from ..comun.http import ClienteHTTP, NoEncontrado

URL = "https://ec.europa.eu/eurostat/api/dissemination"
WEB = "https://ec.europa.eu/eurostat/databrowser/view"

# Prefijos de las etiquetas del XML que describe cada tabla
SDMX = "{http://www.sdmx.org/resources/sdmxml/schemas/v2_1/structure}"
COMUN = "{http://www.sdmx.org/resources/sdmxml/schemas/v2_1/common}"
IDIOMA = "{http://www.w3.org/XML/1998/namespace}lang"


class ErrorEurostat(Exception):
    """Eurostat no puede atender la petición."""


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def tabla(self, id, refrescar=False, **parametros):
        """Una tabla en formato JSON-stat. Los textos vienen en inglés."""
        url = f"{URL}/statistics/1.0/data/{id}"
        try:
            return self.http.get_json(url, {"lang": "en", **parametros}, refrescar)
        except NoEncontrado:
            raise ErrorEurostat(f"Eurostat no tiene la tabla {id}.") from None
        except HTTPError as error:
            if error.response.status_code == 413:
                raise ErrorEurostat(f"La tabla {id} es demasiado grande para pedirla así. "
                                    "Usa más filtros.") from None
            raise ErrorEurostat(f"Eurostat no acepta esta petición: {error}") from error

    def tabla_en_csv(self, id, filtros):
        """La misma tabla por su otra API, SDMX 3.0. Devuelve también la dirección."""
        elegidos = "".join(f"&c[{variable}]={','.join(codigos)}"
                           for variable, codigos in filtros.items())
        url = (f"{URL}/sdmx/3.0/data/dataflow/ESTAT/{id}/1.0"
               f"?compress=false&format=csvdata&formatVersion=2.0{elegidos}")
        return url, pd.read_csv(io.BytesIO(self.http.get_bytes(url, refrescar=True)), dtype=str)

    def estructura(self, id):
        """{variable: (descripción, {código: nombre})}, sin descargar ningún dato."""
        url = (f"{URL}/sdmx/2.1/dataflow/ESTAT/{id}"
               "?references=descendants&detail=referencepartial")
        try:
            xml = ET.fromstring(self.http.get_bytes(url))
        except NoEncontrado:
            raise ErrorEurostat(f"Eurostat no tiene la tabla {id}.") from None

        descripciones = {c.get("id"): _nombre(c) for c in xml.iter(f"{SDMX}Concept")}
        listas = {lista.get("id"): {c.get("id"): _nombre(c) for c in lista.iter(f"{SDMX}Code")}
                  for lista in xml.iter(f"{SDMX}Codelist")}
        variables = {}
        for dimension in xml.iter(f"{SDMX}Dimension"):
            nombre = dimension.get("id")
            lista = dimension.find(f".//{SDMX}Enumeration/Ref").get("id")
            variables[nombre] = (descripciones[nombre], listas[lista])
        return variables

    def indice(self):
        """Todas las tablas de Eurostat, con el tema en el que están."""
        contenido = self.http.get_bytes(f"{URL}/catalogue/toc/txt?lang=en")
        return pd.read_csv(io.BytesIO(contenido), sep="\t", dtype=str)


def _nombre(elemento):
    """El nombre en inglés de un elemento del XML, que los trae en varios idiomas."""
    return next(n.text for n in elemento.findall(f"{COMUN}Name") if n.get(IDIOMA) == "en")
