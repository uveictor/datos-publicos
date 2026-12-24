"""Microdatos del INE: las respuestas de cada hogar o persona encuestada.

El INE los publica en ZIP, con los datos en CSV y en otros formatos. Algunos
traen dentro un ZIP por fichero (hogares, personas, gastos...). Aparte está el
diseño de registro: un Excel con cada variable y lo que significan sus códigos.
"""
import difflib
import gzip
import hashlib
import io
import os
import re
import shutil
import tempfile
import zipfile
from datetime import date
from pathlib import PurePosixPath

import pandas as pd

from ..comun.filtros import buscar_variable
from ..comun.fuente import ConFuente
from ..comun.territorio import nivel_mas_pequeno
from ..comun.texto import normalizar
from ..comun.tiempo import frecuencia
from ..comun.zip_remoto import abrir_zip
from .api import ErrorINE

# 'CSV/EPA_2026T3.tab' o 'EPFhogar.zip', pero no 'disreg_ecv25.zip'
ES_CSV = re.compile(r"CSV.*\.(csv|tab)$", re.IGNORECASE)
ES_DISENO = re.compile(r"dis\w{0,3}reg|dr_", re.IGNORECASE)


class Encuesta(ConFuente):
    """Un fichero de microdatos. Se usa igual que una tabla."""

    siglas = "INE"
    separador = "\t"
    codificacion = "utf-8"

    def __init__(self, nombre, periodo, url, http, fichero=None, diseno=""):
        self.nombre = nombre
        self.periodo = periodo
        self.url = url
        self.url_diseno = diseno
        self.http = http
        self._zip = abrir_zip(url, http.sesion)
        self.fichero, self._miembro = self._elegir(fichero)
        self._interior = None
        self._variables = None

    def __repr__(self):
        return f"Microdatos del INE, {self.nombre}, {self.periodo}: {self.fichero}"

    def info(self, variable=None):
        """Sin nada, las variables del fichero. Con una variable, sus códigos."""
        variables, codigos = self._leer_diseno()
        if variable is None:
            return variables.drop(columns="tipo")
        variable = buscar_variable(variable, list(variables["variable"]))
        if variable not in codigos:
            descripcion = variables.set_index("variable")["descripcion"][variable]
            raise ValueError(f"«{variable}» no tiene códigos, sus valores se leen tal cual. "
                             f"Descripción: {descripcion}")
        return codigos[variable]

    def datos(self, columnas=None, etiquetas=False, refrescar=False):
        """Una fila por hogar, persona o lo que recoja el fichero.

        columnas: solo esas variables, ["CCAA", "FACTOR"]. Ahorra mucha memoria.
        etiquetas: True cambia los códigos por su significado, "13" por "Madrid"
        """
        variables, codigos = self._leer_diseno()
        ruta = self._guardar_csv(refrescar)
        if columnas:
            columnas = [buscar_variable(c, self._columnas(ruta)) for c in columnas]

        # Los códigos se leen como texto: '01' no es el número 1
        texto = set(variables.loc[variables["tipo"] == "A", "variable"])
        df = self._leer(ruta, columnas, texto)
        if columnas:
            df = df[columnas]
        for columna in texto.intersection(df.columns):
            df[columna] = df[columna].str.strip()
            if etiquetas and columna in codigos:
                nombres = codigos[columna].set_index("codigo")["nombre"]
                # Un código que no está en el diseño se deja como viene
                df[columna] = df[columna].map(nombres).fillna(df[columna])
        return df.copy()   # junta en memoria las columnas cambiadas, y pandas no avisa

    def nivel(self):
        """El territorio más pequeño que se puede separar y de qué periodo son los datos.

        Cada fila es una respuesta, así que el resto del detalle son todas las variables.
        """
        _, codigos = self._leer_diseno()
        fechas = pd.DataFrame({"periodo": [self.periodo], "fecha": pd.NaT})
        territorio, variable = nivel_mas_pequeno(codigos)
        return {"territorio": territorio, "variable": variable, "tiempo": frecuencia(fechas)}

    def origen(self):
        """Fuente, dirección y fecha de consulta, para citar los datos."""
        return {"fuente": "INE (www.ine.es)",
                "tipo": "microdatos", "id": f"{self.nombre} {self.periodo}, {self.fichero}",
                "nombre": "", "url": self.url, "consultado": date.today().isoformat()}

    # --- ficheros ---

    def _elegir(self, fichero):
        """El fichero del ZIP que se pide: 'hogar' -> ("EPFhogar", "EPFhogar.zip")"""
        ficheros = ficheros_de_datos(self._zip)
        if len(ficheros) == 1:
            return next(iter(ficheros.items()))
        nombre = elegir_nombre(fichero, list(ficheros), f"{self.nombre}, {self.periodo}")
        return nombre, ficheros[nombre]

    def _columnas(self, ruta):
        return list(pd.read_csv(ruta, sep=self.separador, nrows=0,
                                encoding=self.codificacion).columns)

    def _leer(self, ruta, columnas, texto):
        """Lee la copia guardada. Las variables de 'texto' no se pasan a número."""
        vacios = ["NA", *(" " * n for n in range(10))]
        return pd.read_csv(ruta, sep=self.separador, usecols=columnas,
                           dtype=dict.fromkeys(texto, str), encoding=self.codificacion,
                           keep_default_na=False, na_values=vacios, low_memory=False)

    def _guardar_csv(self, refrescar=False):
        """Deja los datos en la caché, comprimidos, y devuelve su ruta."""
        clave = hashlib.sha256(f"{self.url} {self._miembro}".encode()).hexdigest()[:12]
        nombre = re.sub(r"\W+", "_", self.fichero)   # algunos llevan barras o puntos
        ruta = self.http.carpeta / "microdatos" / f"{nombre}_{clave}.csv.gz"
        if ruta.exists() and not refrescar:
            return ruta
        ruta.parent.mkdir(parents=True, exist_ok=True)
        provisional = ruta.with_suffix(".parcial")   # por si se corta a medias
        with self._abrir_csv() as origen, gzip.open(provisional, "wb", compresslevel=5) as copia:
            shutil.copyfileobj(origen, copia, 1024 * 1024)
        provisional.replace(ruta)
        return ruta

    def _abrir_csv(self):
        if not self._miembro.lower().endswith(".zip"):
            return self._zip.open(self._miembro)
        for miembro in self._zip_interior().namelist():
            if ES_CSV.match(miembro):
                return self._zip_interior().open(miembro)
        raise ErrorINE(f"«{self.fichero}» no viene en CSV. Descárgalo de {self.url}")

    def _zip_interior(self):
        if self._interior is None:
            self._interior = abrir_interior(self._zip, self._miembro)
        return self._interior

    # --- diseño de registro ---

    def _leer_diseno(self):
        """(variables, {variable: sus códigos})"""
        if self._variables is None:
            excel = self._buscar_excel()
            if excel is None:
                raise ErrorINE(f"{self} no trae un diseño de registro que se pueda leer. "
                               f"Puedes descargarlo de {self.url}")
            self._variables = leer_diseno(excel)
        return self._variables

    def _buscar_excel(self):
        """El Excel del diseño, que puede venir con los datos o en un enlace aparte."""
        candidatos = _excels(self._zip)
        if not candidatos and self.url_diseno:
            contenido = self.http.get_bytes(self.url_diseno)
            if self.url_diseno.lower().endswith(".xlsx"):
                return contenido
            candidatos = _excels(zipfile.ZipFile(io.BytesIO(contenido)))
        if not candidatos and self._miembro.lower().endswith(".zip"):
            candidatos = _excels(self._zip_interior())
        if not candidatos:
            return None
        # Suele haber uno por fichero: el de nombre más parecido, sin contar el año
        def parecido(nombre):
            return difflib.SequenceMatcher(None, _sin_anyo(nombre), _sin_anyo(self.fichero)).ratio()
        return candidatos[max(candidatos, key=parecido)]


def _sin_anyo(nombre):
    """'dr_ECV_Td_2016a2020.xlsx' -> 'ecv_td_'"""
    return re.sub(r"\d.*", "", normalizar(nombre).removeprefix("dr_"))


def abrir_interior(zip, miembro):
    """Un ZIP dentro de otro hay que bajarlo entero para poder abrirlo."""
    copia = tempfile.TemporaryFile()
    with zip.open(miembro) as origen:
        shutil.copyfileobj(origen, copia, 1024 * 1024)
    return zipfile.ZipFile(copia)


def ficheros_de_datos(zip):
    """{nombre: ruta dentro del ZIP} de cada fichero de datos."""
    return {PurePosixPath(m).stem: m for m in zip.namelist()
            if ES_CSV.match(m) or (m.lower().endswith(".zip") and not ES_DISENO.search(m))}


def elegir_nombre(texto, nombres, donde):
    """Encuentra un nombre por una parte: 'hogar' -> 'EPFhogar', no 'EPFmhogar'."""
    if texto:
        buscado = normalizar(texto)
        principio = len(os.path.commonprefix(nombres))
        for prueba in (lambda n: normalizar(n) == buscado,
                       lambda n: normalizar(n[principio:]).startswith(buscado),
                       lambda n: buscado in normalizar(n)):
            encontrados = [n for n in nombres if prueba(n)]
            if len(encontrados) == 1:
                return encontrados[0]
    elif all(n.startswith(min(nombres, key=len)) for n in nombres):
        return min(nombres, key=len)   # 'datos_1t23' antes que su anexo 'datos_1t23_a'
    raise ValueError(f"{donde} tiene varios ficheros. Di cuál quieres: {', '.join(nombres)}")


def _excels(zip):
    """{nombre: contenido} de los Excel de diseño, también si van en otro ZIP."""
    excels = {}
    for miembro in zip.namelist():
        nombre = PurePosixPath(miembro).name
        if not ES_DISENO.search(nombre):
            continue
        if nombre.lower().endswith(".xlsx"):
            excels[nombre] = zip.read(miembro)
        elif nombre.lower().endswith(".zip"):
            excels.update(_excels(zipfile.ZipFile(io.BytesIO(zip.read(miembro)))))
    return excels


def leer_diseno(excel):
    """Lee el Excel del INE: (variables, {variable: sus códigos})

    La primera hoja describe las variables y nombra el diccionario de cada una.
    Los diccionarios están en las demás hojas, uno debajo de otro.
    """
    hojas = pd.read_excel(io.BytesIO(excel), sheet_name=None, header=None, dtype=str)
    diseno, *otras = hojas.values()

    cabecera = diseno.index[diseno[0].map(normalizar).isin(["variable", "variables"])][0]
    # Los títulos cambian un poco de una encuesta a otra: vale la primera palabra
    diseno.columns = diseno.loc[cabecera].map(lambda t: normalizar(t).split()[0].rstrip("s"))
    diseno = diseno.loc[:, ~diseno.columns.duplicated()]
    diseno = diseno.loc[cabecera + 1:].dropna(subset=["variable", "tipo"])
    variables = pd.DataFrame({
        "variable": diseno["variable"].str.strip(),
        "descripcion": diseno["descripcion"].fillna("").str.split().str.join(" "),
        "tipo": diseno["tipo"].str.strip()}).reset_index(drop=True)

    diccionarios = {}
    for hoja in otras:
        diccionarios.update(_leer_diccionarios(hoja))
    codigos = {}
    for variable, nombre in zip(variables["variable"], diseno["diccionario"]):
        if normalizar(nombre) in diccionarios:
            codigos[variable] = diccionarios[normalizar(nombre)]
    variables["codigos"] = [len(codigos.get(v, [])) for v in variables["variable"]]
    return variables, codigos


def _leer_diccionarios(hoja):
    """Cada diccionario es su nombre, una fila «Código, Descripción» y los códigos."""
    if hoja.shape[1] < 2:
        return {}
    filas = [("" if pd.isna(a) else a.strip(), "" if pd.isna(b) else " ".join(b.split()))
             for a, b in zip(hoja[0], hoja[1])]
    diccionarios, actual = {}, None
    for (primera, segunda), (siguiente, _) in zip(filas, [*filas[1:], ("", "")]):
        if normalizar(siguiente) == "codigo":
            actual = diccionarios.setdefault(normalizar(primera), [])
        elif actual is not None and primera and segunda and normalizar(primera) != "codigo":
            actual.append((primera, segunda))
    return {nombre: pd.DataFrame(filas, columns=["codigo", "nombre"])
            for nombre, filas in diccionarios.items()}
