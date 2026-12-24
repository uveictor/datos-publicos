"""Una tabla de afiliados o de bases de cotización. Se usa igual que una del INE."""
import math
import re
from datetime import date

import numpy as np
import pandas as pd

from ..comun.filtros import buscar_valor, buscar_variable, en_lista
from ..comun.fuente import ConFuente
from ..comun.territorio import nivel_mas_pequeno
from ..comun.texto import normalizar
from .api import MAXIMO, direccion

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
# «28. Madrid», «A. AGRICULTURA...» o «51 DIMISION...»: el código va delante del nombre
CON_CODIGO = re.compile(r"(\d+|[A-Z](?=\. ))[._ ]\s*([^\W\d_].*)")
# En las de bases, unas filas son personas y otras, dinero
MEDIDAS = {"cotizantes": "Cotizantes", "cotizantes unicos": "Cotizantes",
           "bases medias": "Euros al mes", "base media": "Euros al mes"}


class Tabla(ConFuente):
    siglas = "Seguridad Social"

    def __init__(self, id, nombre, ruta, actualizada, api):
        self.id, self.nombre, self.ruta, self.api = id, nombre, ruta, api
        self.actualizada = actualizada
        self._formulario = None

    def __repr__(self):
        return f"Tabla {self.id} de la Seguridad Social: {self.nombre}"

    def info(self, variable=None):
        """Sin nada, las variables de la tabla. Con una variable, sus valores."""
        if variable:
            return self.variables[buscar_variable(variable, list(self.variables))]
        return pd.DataFrame([
            {"variable": nombre, "valores": len(valores),
             "ejemplos": ", ".join(valores["nombre"].head(3))}
            for nombre, valores in self.variables.items()])

    def datos(self, filtros=None, ultimos=None, desde=None, hasta=None, refrescar=False):
        """Descarga la tabla como DataFrame, con una fila por dato.

        filtros: {"Provincias": ["Madrid", "Sevilla"], "Sexo": "Mujer"}, o sus códigos
        ultimos: número de meses más recientes
        desde, hasta: "2020" o "2020-03"
        """
        if refrescar:
            self._formulario = self.api.variables(self.ruta, refrescar=True)
        elegidos = {}
        for nombre, pedidos in (filtros or {}).items():
            variable = buscar_variable(nombre, list(self.variables))
            valores = self.variables[variable]
            elegidos[variable] = sorted({int(buscar_valor(pedido, valores, variable).name)
                                         for pedido in en_lista(pedidos)})
        resto = [elegidos.get(variable, list(range(len(valores))))
                 for variable, valores in self.variables.items()]

        meses = self._meses(ultimos, desde, hasta)
        if not meses:
            raise ValueError("No hay datos para esas fechas.")
        # Las tablas más grandes no caben en una sola petición: se piden varios meses cada vez
        caben = MAXIMO // math.prod(len(posiciones) for posiciones in resto)
        partes = [ordenar(self.api.datos(self.ruta, [meses[i:i + caben], *resto], refrescar))
                  for i in range(0, len(meses), caben)]
        return self._con_fuente(pd.concat(partes, ignore_index=True))

    def nivel(self):
        """El mayor detalle que da la tabla: por provincia y mes, por comunidad y mes..."""
        territorio, variable = nivel_mas_pequeno(self.variables)
        return {"territorio": territorio, "variable": variable, "tiempo": "mensual"}

    def origen(self):
        """Fuente, dirección y fechas, para citar los datos."""
        return {"fuente": "Tesorería General de la Seguridad Social (www.seg-social.es)",
                "tipo": "tabla", "id": self.id, "nombre": self.nombre,
                "url": direccion(self.ruta), "actualizado": f"{self.actualizada:%Y-%m-%d}",
                "consultado": date.today().isoformat()}

    @property
    def variables(self):
        """{nombre de la variable: DataFrame con sus valores}"""
        return {nombre: separar(valores)
                for nombre, valores in list(self._leer_formulario().items())[1:]}

    def _leer_formulario(self):
        if self._formulario is None:
            self._formulario = self.api.variables(self.ruta)
        return self._formulario

    def _meses(self, ultimos, desde, hasta):
        """Las posiciones que ocupan en el formulario los meses pedidos."""
        periodos = next(iter(self._leer_formulario().values()))
        fechas = pd.Series([leer_mes(periodo) for periodo in periodos])
        if desde:
            fechas = fechas[fechas >= pd.Period(str(desde)).start_time]
        if hasta:
            fechas = fechas[fechas <= pd.Period(str(hasta)).end_time]
        return sorted(fechas.nlargest(ultimos).index if ultimos else fechas.index)


def ordenar(fichero):
    """De PC-Axis a una fila por dato.

    El fichero dice los valores de cada variable y luego todas las cifras seguidas. Para
    recorrerlas, la última variable es la que cambia más deprisa.
    """
    cabecera, cifras = fichero.split("DATA=", 1)
    variables = [nombre for clave in ("STUB", "HEADING")
                 for nombre in _textos(cabecera, clave)]
    valores = [_textos(cabecera, f'VALUES("{nombre}")') for nombre in variables]
    casillas = np.indices([len(v) for v in valores]).reshape(len(valores), -1)

    meses = pd.Series(valores[0])
    fechas = pd.to_datetime(meses.map(leer_mes))
    df = pd.DataFrame({"fecha": fechas.to_numpy()[casillas[0]],
                       "periodo": fechas.dt.strftime("%YM%m").to_numpy()[casillas[0]]})
    for nombre, textos, posiciones in zip(variables[1:], valores[1:], casillas[1:]):
        separados = separar(textos)
        df[nombre] = separados["nombre"].to_numpy()[posiciones]
        if separados["codigo"].any():
            df[f"{nombre}_codigo"] = separados["codigo"].to_numpy()[posiciones]
    df["valor"] = pd.to_numeric(pd.Series(cifras.rstrip("; \r\n").split()), errors="coerce")
    df["unidad"] = _textos(cabecera, "UNITS")[0]
    if set(map(normalizar, valores[-1])) <= set(MEDIDAS):
        df["unidad"] = df[variables[-1]].map(normalizar).map(MEDIDAS)
        # Donde no hay cotizantes, la base no es cero: no la hay
        df.loc[(df["unidad"] == "Euros al mes") & (df["valor"] == 0), "valor"] = np.nan
    provisional = meses.str.endswith("(p)").to_numpy()[casillas[0]]
    df["estado"] = np.where(provisional, "Provisional", "")
    return df


def separar(textos):
    """Los valores de una variable, con el código aparte si lo llevan: «28. Madrid»."""
    partes = [CON_CODIGO.fullmatch(texto) for texto in textos]
    # Solo son códigos si los llevan todos, quitando el total y el «No consta»
    if len(textos) < 5 or partes.count(None) > 2:
        partes = [None] * len(textos)
    codigos = [parte[1] if parte else "" for parte in partes]
    largo = max(map(len, codigos))
    return pd.DataFrame({"id": textos,
                         "codigo": [c.zfill(largo) if c else "" for c in codigos],
                         "nombre": [parte[2] if parte else texto
                                    for parte, texto in zip(partes, textos)]}, dtype=str)


def leer_mes(periodo):
    """Cada tabla lo escribe a su manera: 202611, 20261130, «Noviembre 2026»..."""
    if periodo[:6].isdigit():
        return pd.Timestamp(int(periodo[:4]), int(periodo[4:6]), 1)
    mes, anyo = normalizar(periodo).split()[:2]
    return pd.Timestamp(int(anyo), MESES.index(mes) + 1, 1)


def _textos(cabecera, clave):
    """Lo que va entre comillas en una línea de la cabecera: STUB="Periodo","Sexo";"""
    linea = re.search(rf'^{re.escape(clave)}=(".*?");\s*$', cabecera, re.S | re.M)
    return re.findall(r'"([^"]*)"', linea[1]) if linea else []
