"""Convierte lo que responde el INE en un DataFrame. Vale para tablas y series."""
import re

import pandas as pd

# Columnas que siempre están, aparte de las variables de cada tabla
FIJAS = ["fecha", "periodo", "valor", "unidad", "escala", "estado", "secreto", "serie_id"]

# '2022', '2023T4', '2025M12', '2025 (avance)'
PERIODO = re.compile(r"(\d{4})(?:([TM])(\d{1,2}))?\s*(?:\((.+)\))?$")


def intervalo(desde, hasta):
    """Fechas como las pide el INE: intervalo("2020", "2021-06") -> "20200101:20210630" """
    primero = f"{pd.Period(str(desde)).start_time:%Y%m%d}" if desde else ""
    ultimo = f"{pd.Period(str(hasta)).end_time:%Y%m%d}" if hasta else ""
    return f"{primero}:{ultimo}"


def ordenar(series, grupos=None):
    """Una fila por dato. 'grupos' es {id de un valor: columnas en las que puede ir}."""
    filas = []
    for serie in series:
        comun = _columnas_variables(serie["MetaData"], grupos or {})
        comun["unidad"] = _nombre(serie.get("Unidad"))
        comun["escala"] = _nombre(serie.get("Escala"))
        comun["serie_id"] = serie.get("COD")
        for dato in serie["Data"]:
            filas.append({**comun, **_leer_periodo(dato), "valor": dato.get("Valor"),
                          "secreto": dato.get("Secreto", False)})

    df = pd.DataFrame(filas)
    if df.empty:
        return pd.DataFrame(columns=FIJAS)
    df["fecha"] = pd.to_datetime(df["fecha"])
    df["valor"] = pd.to_numeric(df["valor"])
    variables = [c for c in df.columns if c not in FIJAS]
    # Un código que está siempre vacío no aporta nada
    variables = [c for c in variables
                 if not c.endswith("_codigo") or df[c].fillna("").ne("").any()]
    return df[["fecha", "periodo", *variables, *FIJAS[2:]]]


def _columnas_variables(metadatos, grupos):
    """Una columna por variable, y otra con su código."""
    columnas = {}
    for valor in metadatos:
        # En un mismo grupo, «Nacional» y «Madrid» son de variables distintas.
        # Se usa el nombre del grupo para que caigan en la misma columna.
        libres = [g for g in grupos.get(valor.get("Id"), []) if g not in columnas]
        columna = libres[0] if libres else valor["Variable"]["Nombre"]
        if columna in FIJAS:
            columna += "_variable"
        columnas[columna] = valor["Nombre"].strip()
        columnas[f"{columna}_codigo"] = valor["Codigo"]
    return columnas


def _nombre(elemento):
    return elemento["Nombre"].strip() if elemento else ""


def _leer_periodo(dato):
    """Fecha de inicio del periodo, su nombre y si es definitivo o provisional."""
    # Las tablas de texto solo dan el nombre del periodo, y algunas ni eso
    texto = dato.get("NombrePeriodo")
    partes = PERIODO.match(texto or "")
    if "Fecha" in dato:
        fecha = pd.Timestamp(dato["Fecha"], unit="ms", tz="Europe/Madrid")
        fecha = fecha.tz_localize(None).normalize()
        estado = _nombre(dato.get("TipoDato"))
    elif partes:
        anyo, tipo, numero, estado = partes.groups()
        mes = 1
        if tipo:
            mes = int(numero) if tipo == "M" else 3 * int(numero) - 2
        fecha = pd.Timestamp(int(anyo), mes, 1)
        texto = texto.split("(")[0].strip()
        estado = (estado or "").capitalize()
    else:
        fecha, estado = None, ""
    return {"fecha": fecha, "periodo": texto, "estado": estado}
