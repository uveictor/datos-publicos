"""Para las fuentes que dan cada tabla entera en un fichero, y hay que filtrarla aquí."""
import pandas as pd

from .filtros import buscar_valor, buscar_variable, en_lista
from .fuente import ConFuente
from .territorio import nivel_mas_pequeno

# Columnas de datos() que no son variables de la tabla
APARTE = {"fecha", "periodo", "valor", "unidad", "secreto"}


class TablaLocal(ConFuente):
    """Lo heredan las tablas de esas fuentes. Cada una lee sus ficheros en _leer()."""

    frecuencia = ""   # "mensual", "trimestral"...

    def __init__(self):
        self._variables = None

    def _leer(self, desde=None, hasta=None, refrescar=False):
        """Los datos de cada fichero que haga falta, del más reciente al más antiguo."""
        raise NotImplementedError

    def info(self, variable=None):
        """Sin nada, las variables de la tabla. Con una variable, sus valores."""
        if variable:
            return self.variables[buscar_variable(variable, list(self.variables))]
        return pd.DataFrame([
            {"variable": nombre, "valores": len(valores),
             "ejemplos": ", ".join(valores["nombre"].head(3))}
            for nombre, valores in self.variables.items()])

    def datos(self, filtros=None, ultimos=None, desde=None, hasta=None, refrescar=False):
        """La tabla como DataFrame, con una fila por dato.

        filtros: {"Provincia": ["Madrid", "Sevilla"]}, con sus nombres o sus códigos
        ultimos: número de periodos más recientes
        desde, hasta: "2020" o "2020-03"
        """
        elegidos = self._elegir(filtros or {})
        partes, periodos = [], set()
        for df in self._leer(desde, hasta, refrescar):
            if desde:
                df = df[df["fecha"] >= pd.Period(str(desde)).start_time]
            if hasta:
                df = df[df["fecha"] <= pd.Period(str(hasta)).end_time]
            periodos |= set(df["fecha"].unique())
            for columna, valores in elegidos.items():
                df = df[df[columna].isin(valores)]
            partes.append(df)
            if ultimos and len(periodos) >= ultimos:
                break   # no hace falta leer ficheros más antiguos
        df = pd.concat(partes) if partes else pd.DataFrame()
        if ultimos and len(df):
            df = df[df["fecha"].isin(sorted(periodos)[-ultimos:])]
        if df.empty:
            raise ValueError("No hay datos para esos filtros y fechas.")
        df = df.sort_values("fecha", kind="stable").reset_index(drop=True)
        return self._con_fuente(df)

    def nivel(self):
        """El mayor detalle que da la tabla: por municipio y mes, por provincia y año..."""
        territorio, variable = nivel_mas_pequeno(self.variables)
        return {"territorio": territorio, "variable": variable, "tiempo": self.frecuencia}

    @property
    def variables(self):
        """{nombre de la variable: DataFrame con sus valores}"""
        if self._variables is None:
            df = next(iter(self._leer()))
            self._variables = {
                columna: _valores(df, columna) for columna in df.columns
                if columna not in APARTE and not columna.endswith("_codigo")}
        return self._variables

    def _elegir(self, filtros):
        """De los filtros a {columna: valores}. Por código, si lo hay: los nombres cambian."""
        elegidos = {}
        for nombre, pedidos in filtros.items():
            variable = buscar_variable(nombre, list(self.variables))
            valores = self.variables[variable]
            filas = [buscar_valor(pedido, valores, variable) for pedido in en_lista(pedidos)]
            if valores["codigo"].any():
                elegidos[f"{variable}_codigo"] = [fila["codigo"] for fila in filas]
            else:
                elegidos[variable] = [fila["nombre"] for fila in filas]
        return elegidos


def _valores(df, columna):
    codigo = f"{columna}_codigo"
    if codigo not in df.columns:
        nombres = df[columna].dropna().drop_duplicates()
        return pd.DataFrame({"id": nombres, "codigo": "", "nombre": nombres}, dtype=str
                            ).reset_index(drop=True)
    valores = df[[codigo, columna]].dropna().drop_duplicates(codigo).sort_values(codigo)
    return pd.DataFrame({"id": valores[codigo], "codigo": valores[codigo],
                         "nombre": valores[columna]}, dtype=str).reset_index(drop=True)
