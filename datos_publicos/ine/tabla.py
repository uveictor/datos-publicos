"""Una tabla del INE: qué contiene, sus datos y su origen.

El INE tiene dos clases de tabla y las dos se usan igual desde fuera:

- Con grupos (Tempus 3): los valores se filtran por número, tv=3:74.
- De texto (tpx y PC-Axis): se filtran por nombre, tv=sexo:mujeres.
"""
from datetime import date

import pandas as pd

from ..comun.filtros import buscar_valor, buscar_variable, en_lista
from ..comun.fuente import ConFuente
from ..comun.http import NoEncontrado
from ..comun.territorio import nivel_mas_pequeno
from ..comun.tiempo import frecuencia
from .api import URL, ErrorINE, pagina_de_tabla
from .publicado import csv_publicado, series_publicadas
from .respuesta import intervalo, ordenar


class Tabla(ConFuente):
    siglas = "INE"

    def __init__(self, id, api, nombre=""):
        self.id = str(id)
        self.api = api
        self.nombre = nombre
        self._variables = None
        self._con_grupos = None

    def __repr__(self):
        return f"Tabla {self.id} del INE" + (f": {self.nombre}" if self.nombre else "")

    def info(self, variable=None):
        """Sin nada, las variables de la tabla. Con una variable, sus valores.

        'filtro' es lo que espera la API del INE en tv=, por si se usa ine.api().
        """
        if variable:
            return self.variables[buscar_variable(variable, list(self.variables))]
        return pd.DataFrame([
            {"variable": nombre, "valores": len(valores),
             "ejemplos": ", ".join(valores["nombre"].head(3))}
            for nombre, valores in self.variables.items()
        ])

    def datos(self, filtros=None, ultimos=None, desde=None, hasta=None, refrescar=False):
        """Descarga la tabla como DataFrame, con una fila por dato.

        filtros: {"Provincias": "Madrid", "Sexo": ["Hombres", "Mujeres"]}
        ultimos: número de periodos más recientes
        desde, hasta: "2020", "2020-03" o "2020-03-15"
        """
        parametros = {}
        if filtros:
            parametros["tv"] = self._traducir(filtros)
        if ultimos:
            parametros["nult"] = ultimos
        # Las tablas de texto no admiten fechas: esas se filtran después
        if (desde or hasta) and self.con_grupos:
            parametros["date"] = intervalo(desde, hasta)

        df = ordenar(self._pedir_datos(refrescar=refrescar, **parametros),
                     self._grupos_por_valor())

        if desde or hasta:
            if df["fecha"].isna().all():
                raise ValueError("Esta tabla no indica fechas: quita 'desde' y 'hasta'. "
                                 "Mira en info() si el periodo es una variable.")
            inicio = pd.Period(str(desde)).start_time if desde else df["fecha"].min()
            fin = pd.Period(str(hasta)).end_time if hasta else df["fecha"].max()
            df = df[df["fecha"].between(inicio, fin)]
        if df.empty:
            raise ValueError("No hay datos para esos filtros y fechas.")
        return self._con_fuente(df.reset_index(drop=True))

    def nivel(self):
        """El mayor detalle que da la tabla: por provincia y mes, por país y año..."""
        territorio, variable = nivel_mas_pequeno(self.variables)
        return {"territorio": territorio, "variable": variable,
                "tiempo": frecuencia(self.datos(ultimos=2))}

    def series(self, filtros=None):
        """Las series de la tabla con su identificador, para usarlo en ine.serie()."""
        df = self.datos(filtros, ultimos=1)
        if df["serie_id"].isna().all():
            raise ValueError("El INE no da identificador a las series de esta tabla: "
                             "elígelas con 'filtros' en datos().")
        variables = [v for v in df.columns if v in self.variables]
        return df[["serie_id", *variables, "unidad", "periodo", "valor"]]

    def origen(self):
        """Fuente, dirección y fecha de consulta, para citar los datos."""
        return {"fuente": "INE (www.ine.es)",
                "tipo": "tabla", "id": self.id, "nombre": self.nombre,
                "url": f"{URL}/DATOS_TABLA/{self.id}",
                "consultado": date.today().isoformat()}

    def enlace(self):
        return pagina_de_tabla(self.id, self.con_grupos)

    def publicado(self, filas):
        if self.con_grupos:
            return series_publicadas(filas, self.api, self.variables)
        return csv_publicado(filas, self.id, self.api)

    # --- variables y filtros ---

    @property
    def variables(self):
        """{nombre de la variable: DataFrame con sus valores}"""
        self._leer_variables()
        return self._variables

    @property
    def con_grupos(self):
        """True si es de Tempus 3, False si es de texto."""
        self._leer_variables()
        return self._con_grupos

    def _leer_variables(self):
        if self._variables is not None:
            return
        try:
            self._con_grupos = not self.id.endswith(".px")
            if self._con_grupos:
                self._variables = self._variables_con_grupos()
        except NoEncontrado:
            # Solo las tablas con grupos responden a esa petición
            self._con_grupos = False
        if not self._con_grupos:
            self._variables = self._variables_de_texto()

    def _variables_con_grupos(self):
        variables = {}
        for grupo in self.api.pedir("GRUPOS_TABLA", self.id):
            valores = pd.DataFrame(
                self.api.pedir("VALORES_GRUPOSTABLA", self.id, grupo["Id"]))
            variables[grupo["Nombre"]] = pd.DataFrame({
                "id": valores["Id"], "nombre": valores["Nombre"].str.strip(),
                "codigo": valores["Codigo"],
                "filtro": valores["FK_Variable"].astype(str) + ":" + valores["Id"].astype(str)})
        return variables

    def _variables_de_texto(self):
        # Estas tablas no publican sus variables: se sacan de los propios datos
        variables = {}
        for serie in self._pedir_datos(nult=1):
            for valor in serie["MetaData"]:
                variable = valor["Variable"]
                variables.setdefault(variable["Nombre"], {})[valor["Codigo"]] = {
                    "id": valor["Codigo"], "nombre": valor["Nombre"].strip(),
                    "codigo": valor["Codigo"],
                    "filtro": f"{variable['Codigo']}:{valor['Codigo']}"}
        return {nombre: pd.DataFrame(valores.values())
                for nombre, valores in variables.items()}

    def _traducir(self, filtros):
        """De nombres a lo que entiende el INE: {"Sexo": "Mujeres"} -> ["451:453"]"""
        traducidos = []
        for nombre, elegidos in filtros.items():
            variable = buscar_variable(nombre, list(self.variables))
            traducidos += [buscar_valor(elegido, self.variables[variable], variable)["filtro"]
                           for elegido in en_lista(elegidos)]
        return traducidos

    # --- datos ---

    def _pedir_datos(self, **parametros):
        # det=2 y tip=M traen los nombres completos y el aviso de secreto estadístico
        try:
            return self.api.pedir("DATOS_TABLA", self.id, det=2, tip="M", **parametros)
        except NoEncontrado:
            raise ErrorINE(f"El INE no tiene la tabla {self.id}.") from None
        except ErrorINE as error:
            if "volumen" in str(error):
                raise ErrorINE(f"{error}. La tabla es muy grande: pide menos datos "
                               "con 'filtros'.") from None
            raise

    def _grupos_por_valor(self):
        """{id de un valor: nombres de los grupos en los que está}"""
        if not self.con_grupos:
            return {}
        grupos = {}
        for nombre, valores in self.variables.items():
            for id in valores["id"]:
                grupos.setdefault(id, []).append(nombre)
        return grupos
