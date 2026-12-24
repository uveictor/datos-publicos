"""Llamadas a la API del INE. Es el único sitio que conoce su dirección.

Referencia: https://www.ine.es/dyngs/DAB/index.htm?cid=1100
"""
from requests import HTTPError

from ..comun.http import ClienteHTTP

URL = "https://servicios.ine.es/wstempus/js/ES"
WEB = "https://www.ine.es"


class ErrorINE(Exception):
    """El INE no puede atender la petición."""


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def pedir(self, funcion, *partes, refrescar=False, **parametros):
        """pedir("DATOS_TABLA", 2852, nult=1) -> .../DATOS_TABLA/2852?nult=1"""
        url = "/".join([URL, funcion, *map(str, partes)])
        try:
            respuesta = self.http.get_json(url, parametros or None, refrescar)
        except HTTPError as error:
            raise ErrorINE(f"El INE no acepta esta petición: {error}") from error

        # Los avisos del INE llegan como una respuesta correcta con 'status'
        if isinstance(respuesta, dict) and "status" in respuesta:
            raise ErrorINE(f"El INE responde: «{respuesta['status']}»")
        return respuesta

    def csv_de_la_web(self, id):
        """El CSV que se descarga con el botón de la página de una tabla de texto."""
        if id.endswith(".px"):
            url = f"{WEB}/jaxi/files/_px/es/csv_bdsc/{id}"
        else:
            url = f"{WEB}/jaxi/files/tpx/es/csv_bdsc/{id}.csv"
        return url, self.http.get_bytes(url, refrescar=True).decode("utf-8-sig")


def pagina_de_tabla(id, con_grupos):
    if con_grupos:
        return f"{WEB}/jaxiT3/Tabla.htm?t={id}"
    if id.endswith(".px"):
        carpeta, _, fichero = id.rpartition("/")
        return f"{WEB}/jaxi/Tabla.htm?path=/{carpeta}/&file={fichero}"
    return f"{WEB}/jaxi/Tabla.htm?tpx={id}"
