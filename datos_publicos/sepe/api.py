"""Descarga los datos abiertos del SEPE. Es el único sitio que conoce su dirección.

Son los que anuncia en datos.gob.es:
https://datos.gob.es/es/catalogo/ea0041513-paro-registrado-por-municipio
"""
import io

import pandas as pd

from ..comun.http import ClienteHTTP

URL = "https://sede.sepe.gob.es/es/portaltrabaja/resources/sede/datos_abiertos/datos"
FICHEROS = {"paro": "Paro_por_municipios", "contratos": "Contratos_por_municipios"}
PRIMER_ANYO = 2006


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def anyo(self, id, anyo, refrescar=False):
        """El fichero de un año, de unos 9 MB, tal como viene y todo como texto."""
        contenido = self.http.get_bytes(direccion(id, anyo), refrescar)
        df = pd.read_csv(io.BytesIO(contenido), sep=";", dtype=str, encoding="cp1252", skiprows=1)
        # Los títulos llevan espacios de más, que cambian de un año a otro
        return df.set_axis([" ".join(columna.split()) for columna in df.columns], axis=1)


def direccion(id, anyo):
    return f"{URL}/{FICHEROS[id]}_{anyo}_csv.csv"
