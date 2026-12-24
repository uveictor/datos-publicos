"""Descarga los datos abiertos del Ministerio de Vivienda. Nada más sabe su dirección.

Son los que anuncia en datos.gob.es:
https://datos.gob.es/es/catalogo/e05233601-valor-tasado-de-la-vivienda
"""
import io

import pandas as pd

from ..comun.http import ClienteHTTP

URL = "https://cdn.mivau.gob.es/portal-web-mivau/Datos_MIVAU/CSV"


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def tabla(self, id, refrescar=False):
        """El fichero tal como viene, todo como texto: el código 01 no puede acabar en 1."""
        contenido = self.http.get_bytes(direccion(id), refrescar)
        return pd.read_csv(io.BytesIO(contenido), sep=";", dtype=str, keep_default_na=False,
                           encoding="utf-8-sig")


def direccion(id):
    return f"{URL}/{id}_01.csv"
