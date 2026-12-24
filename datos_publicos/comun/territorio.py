"""Reconoce los territorios de unos datos, vengan escritos como vengan.

El INE dice «Madrid, Comunidad de» (13) y Eurostat, «Comunidad de Madrid» (ES30).
Aquí los dos son la comunidad 13. La lista está en territorios.csv.
"""
import re
from functools import cache
from pathlib import Path

import pandas as pd

from .texto import normalizar

# De mayor a menor. Las comunidades son las regiones NUTS 2 de Eurostat
NIVELES = ["pais", "comunidad", "provincia", "municipio", "distrito", "seccion"]
NACIONAL = {"nacional", "total nacional", "espana"}
TOTAL = {"total", "total provincia"}
NUTS = {2: "pais", 4: "comunidad", 5: "provincia"}   # por el largo del código
# De dónde es la gente, no dónde está. Y Granada también es un país
EXTRANJERO = re.compile("^pais$|^pais de|nacionalidad")
PEQUENOS = {5: "municipio", 7: "distrito", 10: "seccion"}   # igual, en el INE


def territorios(df):
    """El nivel, el código y el nombre del territorio de cada fila de 'df'.

    Quedan vacíos en las filas que no son de un territorio conocido, como «Extranjero».
    """
    if "geo_codigo" in df.columns:
        return _de_eurostat(df)
    encontrados, nacional = [], pd.Series(False, index=df.index)
    for columna in df.columns:
        if not pd.api.types.is_string_dtype(df[columna].dropna()) or columna.endswith("_codigo"):
            continue
        if EXTRANJERO.search(normalizar(columna)):
            continue
        valores = _de_una_columna(df, columna)
        if valores is not None:
            encontrados.append(valores)
        # «Total» solo quiere decir España si la columna es de territorios
        nombres = NACIONAL | TOTAL if valores is not None else NACIONAL
        nacional |= df[columna].map(normalizar).isin(nombres)

    resultado = pd.DataFrame(index=df.index, columns=["nivel", "codigo", "nombre"], dtype=object)
    # Si hay columnas de provincias y de comunidades, manda la provincia
    encontrados.sort(key=lambda t: NIVELES.index(t["nivel"].dropna().iloc[0]), reverse=True)
    for valores in encontrados:
        resultado = resultado.where(resultado["nivel"].notna(), valores)
    resultado.loc[nacional & resultado["nivel"].isna()] = ["pais", "ES", "España"]
    return resultado


def nivel_mas_pequeno(variables):
    """El territorio de mayor detalle y la variable que lo tiene: ("provincia", "Provincias")

    variables: {nombre: DataFrame con las columnas 'nombre' y 'codigo'}
    """
    encontrados = {}
    for variable, valores in variables.items():
        df = pd.DataFrame({variable: valores["nombre"], f"{variable}_codigo": valores["codigo"]})
        for nivel in territorios(df)["nivel"].dropna().unique():
            encontrados.setdefault(nivel, variable)
    if not encontrados:
        return "", ""
    nivel = max(encontrados, key=NIVELES.index)
    return nivel, encontrados[nivel]


def provincias():
    """Código y nombre de las provincias."""
    return _leer().query("nivel == 'provincia'")


def _de_una_columna(df, columna):
    valores = df[columna].dropna().unique()
    if (re.search("municip|distrito|seccion|territori", normalizar(columna))
            and f"{columna}_codigo" in df.columns):
        codigos = df[f"{columna}_codigo"].astype(str)
        niveles = codigos.str.len().map(PEQUENOS).where(codigos.str.isdigit())
        if niveles.notna().any():
            tabla = pd.DataFrame({"nivel": niveles, "codigo": codigos, "nombre": df[columna]},
                                 dtype=object)
            return tabla.where(niveles.notna())
    # Cantabria es a la vez comunidad y provincia: decide el resto de la columna
    aciertos = {nivel: {v: lista[_clave(v)] for v in valores if _clave(v) in lista}
                for nivel, lista in _lista().items()}
    provincias_delante = "provincia" in normalizar(columna)
    nivel = max(aciertos, key=lambda n: (len(aciertos[n]),
                                         (n == "provincia") == provincias_delante))
    if not aciertos[nivel]:
        return None
    filas = df[columna].map(aciertos[nivel])
    return pd.DataFrame({"nivel": filas.notna().map({True: nivel, False: None}),
                         "codigo": filas.str[0], "nombre": filas.str[1]}, dtype=object)


def _de_eurostat(df):
    """Por el código: ES es un país, ES30 una comunidad y ES300 una provincia."""
    # Eurostat separa las islas y no tiene las provincias de Baleares, Las Palmas y Tenerife
    lista = _leer().query("nuts != ''").set_index("nuts")
    codigos = df["geo_codigo"]
    # EU27_2020, EA21, EFTA o DE_TOT no son países, pero se comparan con ellos
    nivel = codigos.map(lambda c: "pais" if re.match("EU|EA|EEA|EFTA|CPC|DE_", c)
                        else NUTS.get(len(c)))
    espanoles = codigos.isin(lista.index) & (codigos != "ES")
    return pd.DataFrame({
        "nivel": nivel,
        "codigo": codigos.where(~espanoles, codigos.map(lista["codigo"])),
        "nombre": codigos.map(lista["nombre"]).fillna(df["geo"])}, dtype=object)


@cache
def _leer():
    ruta = Path(__file__).parent / "territorios.csv"
    return pd.read_csv(ruta, dtype=str, keep_default_na=False)


@cache
def _lista():
    """{"comunidad": {clave del nombre: (código, nombre)}, "provincia": ...}"""
    # «Valencia/València» vale entero, y también cada nombre por separado
    return {nivel: {_clave(nombre): (t.codigo, t.nombre) for t in filas.itertuples()
                    for nombre in [t.nombre, *t.nombre.split("/")]}
            for nivel, filas in _leer().groupby("nivel") if nivel != "pais"}


def _clave(nombre):
    """La misma para «Madrid, Comunidad de» y «Comunidad de Madrid»."""
    return " ".join(sorted(set(re.findall(r"\w+", normalizar(nombre))) - {"de"}))
