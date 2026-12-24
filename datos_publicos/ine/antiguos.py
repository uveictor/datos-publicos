"""Microdatos en formatos que el INE ya no usa: EPF de 2006 a 2015, EPA de 1999 a 2004...

Casi todos son texto sin separar, con cada variable en una posición fija de la
línea. Dónde está cada una venía en documentos de Word, PDF o Excel, distintos en
cada encuesta. Aquí ya están leídos y puestos en común, en la carpeta catalogo:

- antiguos.csv.gz: los ficheros que hay y qué diseño sigue cada uno.
- antiguos_variables.csv.gz: las variables de cada diseño, con su posición.
- antiguos_codigos.csv.gz: qué significa cada código.
"""
import gzip
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from .encuesta import Encuesta, abrir_interior

CATALOGO = Path(__file__).parent / "catalogo"


@cache
def leer_catalogo(nombre):
    return pd.read_csv(CATALOGO / f"{nombre}.csv.gz", dtype=str, keep_default_na=False)


class EncuestaAntigua(Encuesta):
    """Se usa igual que las demás. Solo cambia de dónde salen las variables."""

    codificacion = "latin-1"

    def __init__(self, nombre, periodo, ficha, http):
        """ficha: la fila de antiguos.csv.gz, con el nombre del fichero como índice"""
        self._ficha = ficha
        self.separador = ficha["separador"]
        super().__init__(nombre, periodo, ficha["url"], http)

    def _elegir(self, fichero):
        return self._ficha.name, self._ficha["miembro"]

    def _abrir_csv(self):
        # 'datos.zip>hogares.txt' es un fichero dentro de otro ZIP
        *interiores, fichero = self._miembro.split(">")
        zip = self._zip
        for interior in interiores:
            zip = abrir_interior(zip, interior)
        return zip.open(fichero)

    def _leer_diseno(self):
        if self._variables is None:
            variables, codigos = (
                catalogo[catalogo["diseno"] == self._ficha["diseno"]]
                for catalogo in map(leer_catalogo, ("antiguos_variables", "antiguos_codigos")))
            codigos = {variable: grupo[["codigo", "nombre"]].reset_index(drop=True)
                       for variable, grupo in codigos.groupby("variable")}
            variables = variables.reset_index(drop=True).astype(
                {"inicio": int, "largo": int, "decimales": int})
            variables["codigos"] = [len(codigos.get(v, [])) for v in variables["variable"]]
            self._posiciones = variables.set_index("variable")
            self._variables = variables[["variable", "descripcion", "tipo", "codigos"]], codigos
        return self._variables

    def _columnas(self, ruta):
        return super()._columnas(ruta) if self.separador else list(self._posiciones.index)

    def _leer(self, ruta, columnas, texto):
        if self.separador:
            # Con distintos signos para los decimales, hay que leerlo todo como texto
            df = super()._leer(ruta, columnas, self._columnas(ruta))
            numeros = self._posiciones.index[self._posiciones["tipo"] == "N"]
            for variable in numeros.intersection(df.columns):
                df[variable] = _a_numero(df[variable].str.strip())
            return df
        lineas = self._leer_lineas(ruta)
        datos = {}
        for variable in columnas or self._posiciones.index:
            posicion = self._posiciones.loc[variable]
            inicio = posicion["inicio"] - 1
            trozo = lineas[:, inicio:inicio + posicion["largo"]]
            valores = np.ascontiguousarray(trozo).view(f"S{posicion['largo']}").ravel()
            datos[variable] = _convertir(valores, posicion["tipo"], posicion["decimales"])
        return pd.DataFrame(datos)

    def _leer_lineas(self, ruta):
        """El fichero como una cuadrícula: una fila por línea y una columna por letra."""
        with gzip.open(ruta) as fichero:
            lineas = [linea.rstrip(b"\r\n\x1a") for linea in fichero]
        # Los agrarios mezclan varios tipos de registro, que se distinguen por su largo
        largo = self._ficha["largo"]
        lineas = [linea for linea in lineas if linea and (not largo or len(linea) == int(largo))]
        ancho = (self._posiciones["inicio"] + self._posiciones["largo"]).max() - 1
        # A algunas líneas les faltan los blancos del final
        lineas = np.array([linea[:ancho].ljust(ancho) for linea in lineas], dtype=f"S{ancho}")
        return lineas.view("S1").reshape(len(lineas), ancho)


def _convertir(valores, tipo, decimales):
    """Los códigos quedan como texto. Los números, con sus decimales puestos."""
    # Muchos valores se repiten: se convierte cada uno una sola vez
    distintos, posiciones = np.unique(valores, return_inverse=True)
    textos = pd.Series([valor.decode("latin-1").strip() for valor in distintos], dtype=object)
    textos = textos.where(textos != "")
    if tipo == "N":
        textos = _a_numero(textos, decimales)
    return textos.to_numpy()[posiciones.ravel()]


def _a_numero(textos, decimales=0):
    """'12,5' -> 12.5. Con 2 decimales, '0001250' también es 12.5: la coma no está escrita."""
    textos = textos.where(~textos.isin(["", "."])).str.replace(",", ".")   # '.' es un vacío
    numeros = pd.to_numeric(textos, errors="coerce")
    if numeros.notna().sum() < textos.notna().sum():
        return textos   # hay algo que no es un número: se deja todo como viene
    con_coma = textos.str.contains(".", regex=False, na=False)
    return numeros.where(con_coma, numeros / 10 ** decimales) if decimales else numeros
