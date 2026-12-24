"""Descarga los ficheros del Banco de España. Es el único sitio que conoce su dirección.

El Banco tiene también una API, pero de las series diarias solo da los tres últimos
años. En los ficheros están enteras:
https://www.bde.es/webbe/es/estadisticas/recursos/descargas-completas.html
"""
import csv
import re

import pandas as pd
from requests import HTTPError

from ..comun.http import ClienteHTTP, NoEncontrado

URL = "https://www.bde.es/webbe/es/estadisticas/compartido/datos/csv"

OTRA_API = "https://app.bde.es/bierest/resources/srdatosapp/listaSeries"

CATALOGOS = {"be": "Boletín Estadístico", "si": "Síntesis de indicadores",
             "ti": "Tipos de interés", "tc": "Tipos de cambio",
             "pb": "Encuesta sobre préstamos bancarios"}
# Las que interesan de las 17 columnas de un catálogo, por su posición
COLUMNAS = {0: "id", 3: "tabla", 4: "nombre", 9: "unidad", 10: "frecuencia", 11: "desde",
            12: "hasta", 13: "datos", 14: "titulo", 15: "fuente", 16: "notas"}
FRECUENCIAS = {"DIARIA": "diario", "LABORABLE": "diario", "MENSUAL": "mensual",
               "TRIMESTRAL": "trimestral", "SEMESTRAL": "semestral", "ANUAL": "anual"}
CABECERA = 6   # filas de un cuadro que van antes de los datos


class ErrorBancoEspana(Exception):
    """El Banco de España no puede dar lo que se pide."""


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def catalogo(self):
        """Todas las series, con lo que mide cada una y el cuadro en el que está."""
        filas = []
        for codigo, publicacion in CATALOGOS.items():
            for fila in self._leer(f"catalogo_{codigo}")[1:]:
                # Algunas notas llevan comillas sueltas y salen partidas en varias columnas
                fila = [*fila[:16], ",".join(fila[16:])]
                filas.append([publicacion, *(fila[n].strip() for n in COLUMNAS)])
        series = pd.DataFrame(filas, columns=["publicacion", *COLUMNAS.values()])
        series["tabla"] = series["tabla"].str.upper().str.removesuffix(".CSV")
        series["frecuencia"] = series["frecuencia"].map(FRECUENCIAS)
        series["datos"] = series["datos"].astype(int)
        # Hay series anunciadas que aún no tienen ningún dato
        return series[series["datos"] > 0].reset_index(drop=True)

    def cuadro(self, tabla, refrescar=False):
        """Un cuadro tal como viene: una fila por periodo y una columna por serie."""
        nombre = tabla.lower()
        try:
            filas = self._leer(nombre, refrescar)
        except NoEncontrado:
            # El catálogo llama BE040C a algunos cuadros que en la web son be04c
            otro = re.sub(r"^(be\d\d)0([a-z])$", r"\1\2", nombre)
            try:
                filas = self._leer(otro, refrescar)
            except NoEncontrado:
                raise ErrorBancoEspana(f"El Banco de España no tiene el cuadro {tabla}.") from None
        # El catálogo de la encuesta de préstamos nombra las series por su alias
        ids = filas[2] if nombre.startswith("pb_") else filas[0]
        periodos = [fila for fila in filas[CABECERA:] if fila[0] not in ("FUENTE", "NOTAS")]
        df = pd.DataFrame([fila[1:] for fila in periodos], columns=ids[1:],
                          index=[fila[0] for fila in periodos])
        # Una serie puede estar dos veces en el mismo cuadro
        return df.loc[:, ~df.columns.duplicated()]

    def serie_por_api(self, id, diaria):
        """Una serie por la API. De las diarias solo da los tres últimos años."""
        url = f"{OTRA_API}?idioma=es&series={id}&rango={'36M' if diaria else 'MAX'}"
        try:
            return url, self.http.get_json(url, refrescar=True)[0]
        except HTTPError as error:
            if error.response.status_code != 412:
                raise
            # No conoce los alias de la encuesta de préstamos
            raise ErrorBancoEspana(f"La API del Banco de España no tiene la serie {id}.") from None

    def _leer(self, nombre, refrescar=False):
        contenido = self.http.get_bytes(f"{URL}/{nombre}.csv", refrescar)
        # El fichero es cp1252, pero algunas tildes vienen en UTF-8 («CotizaciÃ³n»)
        contenido = re.sub(rb"\xc3[\x80-\xbf]",
                           lambda letra: letra[0].decode().encode("cp1252", "replace"), contenido)
        texto = contenido.decode("cp1252", "replace")
        return [fila for fila in csv.reader(texto.splitlines()) if fila]
