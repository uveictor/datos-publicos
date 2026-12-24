"""Una tabla de Eurostat. Se usa igual que una del INE."""
from datetime import date

import numpy as np
import pandas as pd

from ..comun.filtros import buscar_valor, buscar_variable, en_lista
from ..comun.fuente import ConFuente
from ..comun.territorio import nivel_mas_pequeno
from .api import URL, WEB

NIVELES = ["aggregate", "country", "nuts1", "nuts2", "nuts3", "city"]


# De más a menos detalle
FRECUENCIAS = {"D": "diario", "W": "semanal", "M": "mensual", "Q": "trimestral",
               "S": "semestral", "A": "anual"}


class Tabla(ConFuente):
    siglas = "Eurostat"

    def __init__(self, id, api, nombre=""):
        self.id = id.lower()
        self.api = api
        self.nombre = nombre
        self._variables = None
        self._descripciones = None
        self._actualizado = None   # lo dice Eurostat al descargar los datos

    def __repr__(self):
        return f"Tabla {self.id} de Eurostat: {self.nombre}"

    def info(self, variable=None):
        """Sin nada, las variables de la tabla. Con una variable, sus valores."""
        if variable:
            return self.variables[buscar_variable(variable, list(self.variables))]
        return pd.DataFrame([
            {"variable": nombre, "descripcion": self._descripciones[nombre],
             "valores": len(valores), "ejemplos": ", ".join(valores["nombre"].head(3))}
            for nombre, valores in self.variables.items()
        ])

    def datos(self, filtros=None, ultimos=None, desde=None, hasta=None, nivel=None,
              refrescar=False):
        """Descarga la tabla como DataFrame, con una fila por dato.

        filtros: {"geo": "Spain", "sex": ["Males", "Females"]}, o sus códigos
        ultimos: número de periodos más recientes
        desde, hasta: "2020" o "2020-03"
        nivel: solo "aggregate" (la UE), "country", "nuts1", "nuts2", "nuts3" o "city"
        """
        parametros = {}
        if nivel:
            if nivel not in NIVELES:
                raise ValueError(f"No existe el nivel «{nivel}». Hay: {', '.join(NIVELES)}")
            parametros["geoLevel"] = nivel
        for nombre, elegidos in (filtros or {}).items():
            variable = buscar_variable(nombre, list(self.variables))
            parametros[variable] = [
                buscar_valor(elegido, self.variables[variable], variable)["codigo"]
                for elegido in en_lista(elegidos)]
        if nivel and "geo" in parametros:
            raise ValueError("Elige los territorios con 'nivel' o con el filtro 'geo', no con "
                             "los dos.")
        if desde:
            parametros["sinceTimePeriod"] = str(desde)
        if hasta:
            parametros["untilTimePeriod"] = str(hasta)
        if ultimos and not (desde or hasta):
            parametros["lastTimePeriod"] = ultimos

        respuesta = self.api.tabla(self.id, refrescar, **parametros)
        self._actualizado = respuesta["updated"][:10]
        df = ordenar(respuesta)
        if ultimos:
            # Eurostat no admite 'ultimos' junto a unas fechas: se eligen aquí
            df = df[df["fecha"].isin(sorted(df["fecha"].unique())[-ultimos:])]
        if df.empty:
            raise ValueError("No hay datos para esos filtros y fechas.")
        return self._con_fuente(df.reset_index(drop=True))

    def nivel(self):
        """El mayor detalle que da la tabla: por provincia y mes, por país y año..."""
        territorio, variable = nivel_mas_pequeno(self.variables)
        hay = set(self.variables["freq"]["codigo"])
        tiempo = next((nombre for codigo, nombre in FRECUENCIAS.items() if codigo in hay), "")
        return {"territorio": territorio, "variable": variable, "tiempo": tiempo}

    def origen(self):
        """Fuente, dirección y fechas, para citar los datos."""
        return {"fuente": "Eurostat (ec.europa.eu/eurostat)", "tipo": "tabla", "id": self.id,
                "nombre": self.nombre,
                "url": f"{URL}/statistics/1.0/data/{self.id}",
                "actualizado": self._actualizado, "consultado": date.today().isoformat()}

    def enlace(self):
        return f"{WEB}/{self.id}/default/table"

    def publicado(self, filas):
        variables = [v for v in self.variables if f"{v}_codigo" in filas]
        codigos = filas[[f"{v}_codigo" for v in variables]].set_axis(variables, axis=1)
        # Con muchos valores la dirección no cabe: de esa variable se piden todos
        filtros = {v: codigos[v].unique() for v in variables if codigos[v].nunique() <= 50}
        filtros["TIME_PERIOD"] = [f"ge:{filas['periodo'].min()}+le:{filas['periodo'].max()}"]
        url, web = self.api.tabla_en_csv(self.id, filtros)
        web = web.set_index([*variables, "TIME_PERIOD"])["OBS_VALUE"]

        claves = pd.MultiIndex.from_frame(codigos.assign(TIME_PERIOD=filas["periodo"]))
        hay = claves.isin(web.index)
        valores = pd.to_numeric(web.reindex(claves[hay]), errors="coerce").to_numpy()
        return pd.DataFrame({"publicado": valores, "margen": 0.0, "ver_en": url},
                            index=filas.index[hay])

    @property
    def variables(self):
        """{nombre de la variable: DataFrame con sus valores}"""
        if self._variables is None:
            estructura = self.api.estructura(self.id)
            self._descripciones = {n: descripcion for n, (descripcion, _) in estructura.items()}
            self._variables = {
                n: pd.DataFrame({"codigo": list(valores), "nombre": list(valores.values())})
                for n, (_, valores) in estructura.items()}
        return self._variables


def ordenar(respuesta):
    """De JSON-stat a una fila por dato.

    JSON-stat numera las casillas de la tabla y da {número de casilla: valor}.
    El número se deshace en la posición que ocupa en cada variable.
    """
    valores, estados = respuesta["value"], respuesta.get("status", {})
    casillas = sorted({int(c) for c in [*valores, *estados]})
    nombres_estado = respuesta["extension"].get("status", {}).get("label", {})

    columnas, resto = {}, np.array(casillas, dtype="int64")
    for nombre, tamanyo in reversed(list(zip(respuesta["id"], respuesta["size"]))):
        resto, posiciones = np.divmod(resto, max(tamanyo, 1))
        columnas[nombre] = _valores(respuesta["dimension"][nombre]).iloc[posiciones]
    periodos = columnas.pop("time")["codigo"].to_numpy()

    df = pd.DataFrame({"fecha": _fechas(periodos), "periodo": periodos})
    for nombre, elegidos in reversed(columnas.items()):
        df[nombre] = elegidos["nombre"].to_numpy()
        df[f"{nombre}_codigo"] = elegidos["codigo"].to_numpy()
    df["valor"] = pd.to_numeric(pd.Series([valores.get(str(c)) for c in casillas]))
    df["estado"] = [nombres_estado.get(estados.get(str(c)), "") for c in casillas]
    return df


def _valores(dimension):
    """Los valores de una variable, en el orden en que los numera Eurostat."""
    categoria = dimension["category"]
    codigos = sorted(categoria["index"], key=categoria["index"].get)
    return pd.DataFrame({"codigo": codigos,
                         "nombre": [categoria["label"][c] for c in codigos]}, dtype=str)


def _fechas(periodos):
    """Día en que empieza cada periodo: 2025, 2025-S1, 2025-Q3, 2025-08, 2025-W44..."""
    fechas = {}
    for periodo in set(periodos):
        anyo, _, resto = periodo.partition("-")
        if resto.startswith("W"):
            fechas[periodo] = pd.Timestamp(date.fromisocalendar(int(anyo), int(resto[1:]), 1))
        elif resto.startswith("S"):
            fechas[periodo] = pd.Timestamp(int(anyo), 6 * int(resto[1:]) - 5, 1)
        else:
            fechas[periodo] = pd.Period(periodo).start_time
    return pd.to_datetime([fechas[p] for p in periodos])
