"""Una tabla del Ministerio de Vivienda. Se usa igual que una del INE."""
from datetime import date

import pandas as pd

from ..comun.tabla_local import TablaLocal
from .api import direccion

# Cómo se llama aquí cada columna del Ministerio
NOMBRES = {"NOM_CCAA": "Comunidad", "COD_CCAA": "Comunidad_codigo",
           "NOM_PROV": "Provincia", "COD_PROV": "Provincia_codigo",
           "PROVINCIA": "Provincia", "COD_PROVINCIA": "Provincia_codigo",
           # Dice que es el código postal, pero es el del municipio en el INE
           "NOMBRE_MUNICIPIO": "Municipio", "COD_POSTAL": "Municipio_codigo",
           "TRAMO_POBLACION": "Tamaño del municipio", "CATEGORIA_PARQUE": "Tipo de vivienda",
           "TIPO_VIVIENDA": "Tipo de vivienda", "TIPO_TRANSACCION": "Antigüedad",
           "REGIMEN_VIVIENDA": "Régimen", "ESTADO_CONSTRUCCION": "Estado",
           "TIPOLOGIA_VIVIENDA": "Programa", "TIPO_TRAMITE": "Trámite",
           "ESTADO_TRAMITACION": "Estado"}
VALORES = {"Segunda_Mano": "Segunda mano", "COLECTIVA": "Colectiva",
           "UNIFAMILIAR": "Unifamiliar", "MEDIANA": "Mediana", "PERCENT25": "Percentil 25",
           "PERCENT75": "Percentil 75", "RECUENTO": "Recuento", "Totales": "Total"}
# Las columnas con cifras: qué son y en qué se miden
CIFRAS = {"VALOR_TASADO_EUR_M2": ("Valor tasado", "Euros por metro cuadrado"),
          "PRECIO_MEDIO_SUELO_EUR_M2": ("Precio del suelo", "Euros por metro cuadrado"),
          "NUM_VIVIENDAS": ("Viviendas", "Viviendas"),
          "NUM_TRANSACCIONES": ("Compraventas", "Compraventas"),
          "IMPORTE_TRANSACCIONES_EUR": ("Precio medio", "Euros")}
ALQUILER = {"PRECIO": ("Alquiler mensual", "Euros al mes"),
            "SUPERFICIE": ("Superficie", "Metros cuadrados"),
            "VIVIENDA": ("Viviendas alquiladas", "Viviendas")}


class Tabla(TablaLocal):
    siglas = "Ministerio de Vivienda"

    def __init__(self, ficha, api):
        """ficha: su fila de tablas.csv"""
        super().__init__()
        self.id, self.nombre, self.frecuencia = ficha["id"], ficha["nombre"], ficha["frecuencia"]
        self.api = api

    def __repr__(self):
        return f"Tabla {self.id} del Ministerio de Vivienda: {self.nombre}"

    def origen(self):
        """Fuente, dirección y fecha de consulta, para citar los datos."""
        return {"fuente": "Ministerio de Vivienda y Agenda Urbana (www.mivau.gob.es)",
                "tipo": "tabla", "id": self.id, "nombre": self.nombre,
                "url": direccion(self.id), "consultado": date.today().isoformat()}

    def _leer(self, desde=None, hasta=None, refrescar=False):
        yield ordenar(self.api.tabla(self.id, refrescar))   # todos los años van juntos


def ordenar(original):
    """De las columnas del Ministerio a las de esta librería, con una fila por dato."""
    # El suelo de Navarra viene dos veces
    original = original.drop_duplicates()
    fechas, periodos = _leer_periodos(original)
    variables = pd.DataFrame({"fecha": fechas, "periodo": periodos})
    for columna in original.columns.intersection(list(NOMBRES)):
        variables[NOMBRES[columna]] = original[columna].replace(VALORES)
    if "Comunidad" in variables:
        variables = _separar_territorios(variables)

    if "ELEMENTO" in original.columns:
        medidas = original["ELEMENTO"].map(ALQUILER)
        return variables.assign(
            Dato=medidas.str[0], Medida=original["TIPO_MEDIDA"].replace(VALORES),
            valor=pd.to_numeric(original["VALOR"]), unidad=medidas.str[1])
    cifras = original.columns.intersection(list(CIFRAS))
    partes = []
    for columna in cifras:
        dato, unidad = CIFRAS[columna]
        # Con varias cifras hace falta una columna que diga cuál es cada una
        cual = {"Dato": dato} if len(cifras) > 1 else {}
        partes.append(variables.assign(**cual, valor=_leer_cifra(original, columna),
                                       unidad=unidad))
    # España viene a la vez como comunidad y como provincia
    return pd.concat(partes, ignore_index=True).drop_duplicates()


def _separar_territorios(df):
    """Pone el nivel de cada fila, y deja vacío lo que no es una comunidad o una provincia."""
    # El total de España lleva el código 00, igual que «Ceuta y Melilla» juntas
    espana = df["Comunidad"].str.lower().isin(["nacional", "total nacional"])
    juntas = df["Comunidad"] == "Ceuta y Melilla"
    hay_provincia = ~df["Provincia_codigo"].isin(["", "00"])
    nivel = hay_provincia.map({True: "Provincia", False: "Comunidad"}).mask(espana, "Nacional")
    df = df.assign(Comunidad=df["Comunidad"].mask(espana, "Total Nacional"),
                   Comunidad_codigo=df["Comunidad_codigo"].mask(espana, "00")
                                                          .mask(juntas, "18 y 19"),
                   Provincia=df["Provincia"].where(hay_provincia),
                   Provincia_codigo=df["Provincia_codigo"].where(hay_provincia))
    df.insert(2, "Nivel", nivel)
    return df


def _leer_cifra(original, columna):
    """Lo que no se publica viene como «n.s.», como «.», vacío o, en los precios, como un 0."""
    cifras = pd.to_numeric(original[columna].str.replace(",", "."), errors="coerce")
    if "EUR" in columna:
        return cifras.mask(cifras == 0)
    if columna == "NUM_TRANSACCIONES":   # el total de España lo dejan a 0
        return cifras.mask(original["NIVEL_TERRITORIAL"] == "NACIONAL")
    return cifras


def _leer_periodos(original):
    """El día en que empieza cada periodo, y cómo se escribe: 2026, 2026T3 o 2026M11."""
    anyo = original["AÑO" if "AÑO" in original.columns else "ANIO"]
    if "TRIMESTRE" in original.columns:
        trimestre = original["TRIMESTRE"]
        mes, periodos = trimestre.astype(int) * 3 - 2, anyo + "T" + trimestre
    elif "MES" in original.columns:
        mes = original["MES"].astype(int)
        periodos = anyo + "M" + original["MES"].str.zfill(2)
    else:
        mes, periodos = 1, anyo
    fechas = pd.to_datetime(pd.DataFrame({"year": anyo.astype(int), "month": mes, "day": 1}))
    return fechas, periodos
