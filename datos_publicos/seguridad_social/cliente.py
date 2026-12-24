"""Punto de entrada a la Seguridad Social: los afiliados y las bases de cotización."""
import re
from functools import partial

import pandas as pd

from ..comun.resultados import Resultados
from ..comun.texto import Buscador
from ..comun.varias import una_o_varias
from .api import API
from .tabla import Tabla

# Otras formas de llamar a lo que dicen los títulos, para buscar()
PALABRAS = {"RETA": "autónomos", r"CC\.?AA": "comunidades autónomas",
            "Causa de baja": "despidos dimisiones", "pais": "nacionalidad",
            "base": "salarios sueldos", "Hogar": "domésticas", "seccion": "sector"}
# Las tablas de afiliados tienen números distintos (03m, 03f, 3m), pero las de bases los repiten
PREFIJOS = {"Régimen General": "rg", "Trabajadores Autónomos (RETA)": "reta",
            "Sistema Especial para Empleados de Hogar": "hogar"}


class SeguridadSocial:
    def __init__(self, http=None):
        self._api = API(http)
        self._tablas = None

    def info(self):
        """Qué se puede hacer."""
        return pd.DataFrame([
            ("Ver todo lo que hay", "tablas", "seguridad_social.tablas()"),
            ("No sé cómo se llama", "buscar",
             'seguridad_social.buscar("afiliados por provincia y sexo")'),
            ("Quiero lo que se cobra", "buscar",
             'seguridad_social.buscar("base media por provincia")'),
            ("Sé qué tabla es", "tabla", 'seguridad_social.tabla("03m")'),
        ], columns=["situacion", "usa", "ejemplo"])

    def tablas(self):
        """Todas las tablas. 'grupo' dice qué cuentan: medias del mes, último día, autónomos..."""
        return self._leer_tablas().drop(columns="ruta")

    def tabla(self, id):
        """Abre una tabla. Con una lista, varias."""
        return una_o_varias(id, self._abrir_tabla, "tabla")

    abrir = tabla   # como en las demás fuentes

    def buscar(self, frase, maximo=10):
        """Busca con palabras corrientes. r[1] abre el primer resultado."""
        tablas = self._leer_tablas()
        textos = tablas["grupo"] + " " + tablas["nombre"]
        for titulo, palabras in PALABRAS.items():
            textos = textos.where(~textos.str.contains(titulo), textos + " " + palabras)
        tablas = tablas.assign(puntos=Buscador(textos).puntuar(frase))
        tablas = tablas[tablas["puntos"] > 0].nlargest(maximo, "puntos")
        return Resultados(
            [(t.nombre, t.grupo, f'seguridad_social.tabla("{t.id}")')
             for t in tablas.itertuples()],
            ["nombre", "grupo", "abrir"], [partial(self.tabla, id) for id in tablas["id"]],
            "Prueba con otras palabras, o míralas todas con seguridad_social.tablas().")

    def _leer_tablas(self):
        if self._tablas is None:
            tablas = pd.DataFrame([{**leer_ruta(ruta), "actualizada": dia}
                                   for ruta, dia in self._api.tablas()])
            tablas["actualizada"] = pd.to_datetime(tablas["actualizada"], format="%d/%m/%Y")
            # Alguna está dos veces, y a la vieja le faltan meses: vale la última
            ultimas = tablas.sort_values("actualizada", kind="stable").drop_duplicates(
                "id", keep="last")
            self._tablas = ultimas.sort_index(ignore_index=True)
        return self._tablas

    def _abrir_tabla(self, id):
        tablas = self._leer_tablas()
        ficha = tablas[tablas["id"] == str(id).strip().lower()]
        if ficha.empty:
            raise ValueError(f"La Seguridad Social no tiene la tabla «{id}». "
                             "Míralas con seguridad_social.tablas().")
        ficha = ficha.iloc[0]
        return Tabla(ficha["id"], f"{ficha['grupo']}. {ficha['nombre']}", ficha["ruta"],
                     ficha["actualizada"], self._api)


def leer_ruta(ruta):
    """De ".../...__Afiliados Medios/03m. Por sexo, provincia y regimen.px/" a su ficha."""
    carpeta, fichero = ruta.removesuffix(".px/").split("/")[-2:]
    grupo = carpeta.split("__")[-1]
    numero, nombre = re.match(r"(\d+(?:_\d+|[a-z]+\d*)?)[._ ]*(.*)", fichero).groups()
    return {"id": PREFIJOS.get(grupo, "") + numero.replace("_", ""), "grupo": grupo,
            "nombre": nombre, "ruta": ruta}
