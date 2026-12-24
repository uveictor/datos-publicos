"""Vuelve a pedir unos datos al INE por otro camino, para comprobar los de datos().

Aquí no se usa nada de respuesta.py a propósito: si al leer una tabla se mezclaran dos
provincias, el mismo fallo no se vería.
"""
import csv
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .api import URL


def series_publicadas(filas, api, variables):
    """Cada fila se busca por el identificador de su serie, una a una.

    variables: las que se miran además del número. Las que falten en 'filas' no cuentan
    """
    variables = [v for v in variables if v in filas]

    def pedir(id_y_filas):
        id, suyas = id_y_filas
        fechas = f"{suyas['fecha'].min():%Y%m%d}:{suyas['fecha'].max():%Y%m%d}"
        # tip=AM trae las fechas escritas, 2026-10-01T00:00:00.000+02:00, y lo que mide
        serie = api.pedir("DATOS_SERIE", id, refrescar=True, date=fechas, tip="AM")
        valores = {dato["Fecha"][:10]: dato["Valor"] for dato in serie["Data"]}
        mide = {valor["Nombre"].strip() for valor in serie["MetaData"]}
        if "Total Nacional" in mide:
            mide.add("Total")   # algunas tablas lo escriben así
        # Con el dato de Madrid en la fila de Sevilla, el número está bien y la fila no
        suyas = suyas[suyas[variables].isin(mide).all(axis=1)]
        return [(indice, valores[f"{fecha:%Y-%m-%d}"], 0.0,
                 f"{URL}/DATOS_SERIE/{id}?date={fecha:%Y%m%d}:{fecha:%Y%m%d}&tip=A")
                for indice, fecha in suyas["fecha"].items() if f"{fecha:%Y-%m-%d}" in valores]

    with ThreadPoolExecutor(4) as hilos:   # de pocas en pocas, para no saturar al servidor
        encontradas = [fila for grupo in hilos.map(pedir, filas.groupby("serie_id"))
                       for fila in grupo]
    return como_tabla(encontradas)


def csv_publicado(filas, id, api):
    """Las tablas de texto no tienen series: se miran en el CSV de su página web."""
    url, texto = api.csv_de_la_web(id)
    cabecera, *lineas = csv.reader(texto.splitlines(), delimiter=";")
    # La web escribe «Tipo de material» y la API, «tipo de material»
    columnas = {columna.casefold(): columna for columna in filas.columns}
    # Si hay fechas, el periodo es la penúltima columna, se llame como se llame
    claves = [columnas.get(nombre.casefold(), "periodo") for nombre in cabecera[:-1]]
    # «2025 (avance)» es el periodo 2025
    web = {tuple(re.sub(r" \((avance|provisional)\)$", "", texto) for texto in claves):
           valor for *claves, valor in lineas}

    encontradas = []
    for indice, *valores in filas[claves].itertuples():
        if tuple(valores) in web:
            entero, _, decimales = web[tuple(valores)].partition(",")
            numero = pd.to_numeric(f"{entero.replace('.', '')}.{decimales}", errors="coerce")
            encontradas.append((indice, numero, 0.5 / 10 ** len(decimales), url))
    return como_tabla(encontradas)


def como_tabla(encontradas):
    return pd.DataFrame(encontradas, columns=["indice", "publicado", "margen", "ver_en"]
                        ).set_index("indice")
