"""Punto de entrada a las zonas inundables: verlas, situar puntos y contar población."""
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import pandas as pd

from ..comun.filtros import en_lista
from ..comun.fuente import poner_fuente
from ..mapas import Mapas
from ..mapas.mapa import Mapa, geodataframe
from .api import API, POBLACION, URL, ZONAS

MITECO = ("Ministerio para la Transición Ecológica y el Reto Demográfico (www.miteco.gob.es), "
          "zonas inundables del SNCZI")


class Inundaciones:
    """El periodo es cada cuántos años se espera una inundación así, de media.

    10 es probabilidad alta; 100, media, y 500, baja. Por ríos hay también 50.

    Solo están los tramos de río y de costa que el Ministerio ha estudiado. Que un sitio no
    salga no quiere decir que no se pueda inundar.
    """

    def __init__(self, http=None):
        self._http = http
        self._api = API(http)

    def info(self):
        """Qué se puede hacer."""
        return pd.DataFrame([
            ("Ver las zonas de un municipio", "pintar", 'inundaciones.pintar("Paiporta")'),
            ("Tener sus límites", "zonas", 'inundaciones.zonas("Paiporta", 100)'),
            ("Saber si un sitio es inundable", "situar", "inundaciones.situar(df)"),
            ("Población afectada, por municipio", "poblacion", "inundaciones.poblacion(100)"),
        ], columns=["situacion", "usa", "ejemplo"])

    def zonas(self, municipio, periodo=100, origen="rio"):
        """Las zonas inundables de un municipio. Se descargan con datos().

        municipio: nombre o código
        origen: "rio" o "mar"

        En algún municipio, como Murcia, el Ministerio tarda tanto que no llega a darlas.
        pintar() y situar() sí funcionan en todos.
        """
        capa = _capa(ZONAS, periodo, origen)
        return Mapa("zona inundable", capa, "MITECO", MITECO,
                    f"{URL}/ogc/features/v1/collections/{capa}",
                    partial(self._leer_zonas, municipio, capa))

    def pintar(self, municipio, origen="rio", periodos=None):
        """Un mapa del municipio con sus zonas inundables, más oscuras cuanto más probables.

        periodos: 10, 100 y 500 años, si no se dicen otros. Por mar, 100 y 500

        Las líneas grises son las secciones censales.
        """
        periodos = en_lista(periodos or [p for p in ZONAS.get(origen, (100,)) if p != 50])
        mapas = {periodo: self.zonas(municipio, periodo, origen) for periodo in periodos}
        fondo = Mapas(self._http).mapa("seccion", municipio=municipio)
        secciones = fondo.datos()

        def pedir_imagen(periodo, *como):
            return self._api.imagen(mapas[periodo].id, *como)

        from ..mapas.dibujo import dibujar_zonas  # aquí, porque matplotlib es opcional
        titulo = (f"{secciones['municipio'].iloc[0]}: zonas inundables por "
                  + ("el mar" if origen == "mar" else "ríos"))
        grafico = dibujar_zonas(secciones, periodos, pedir_imagen, titulo)
        # Los mapas de cada periodo se citan igual, menos su nombre
        primero = mapas[periodos[0]]
        cita = primero.cita().replace(primero.id, ", ".join(m.id for m in mapas.values()))
        return poner_fuente(grafico, cita, fondo.cita().replace("Fuente:", "Mapa:"))

    def situar(self, df, longitud="longitud", latitud="latitud", origen="rio"):
        """Si cada punto está en zona inundable. Añade la columna 'periodo_inundacion'.

        Lleva el periodo más corto de los que le afectan: 10 es el mayor riesgo. Vacío si no
        está en ninguna zona estudiada. Son varias consultas por punto: para miles de puntos es
        más rápido zonas().
        """
        if origen not in ZONAS:
            raise ValueError("'origen' puede ser: rio, mar.")

        def el_mas_corto(punto):
            for periodo, capa in ZONAS[origen].items():
                if self._api.hay_zona_en(capa, *punto):
                    return periodo
            return None

        with ThreadPoolExecutor(4) as hilos:   # de pocos en pocos, para no saturar al servidor
            periodos = list(hilos.map(el_mas_corto, zip(df[longitud], df[latitud])))
        return df.assign(periodo_inundacion=pd.array(periodos, dtype="Int64"))

    def poblacion(self, periodo=100, origen="rio"):
        """Habitantes en zona inundable de cada municipio, según el Ministerio.

        Solo están los municipios con zonas de riesgo ya estudiadas. Los de río y los de mar
        no se deben sumar: puede haber gente en las dos zonas.
        """
        capa = _capa(POBLACION, periodo, origen)
        df = self._api.poblacion(capa, origen)
        # A Zaldibar le han puesto sus habitantes en el sitio del código
        df.loc[df["nom_munici"] == "Zaldibar", "id_municip"] = "48095"
        df["municipio_codigo"] = df["id_municip"].str.zfill(5)
        # Se suman las zonas. El total por municipio que trae la capa a veces falta o es -9999
        df = df.groupby("municipio_codigo", as_index=False).agg(
            municipio=("nom_munici", "first"), valor=("habitantes", "sum"))
        return df.assign(unidad="Personas", fuente=f"MITECO, mapa {capa}")

    def _leer_zonas(self, municipio, capa):
        # Los distritos, porque los mapas de municipios tienen los límites simplificados
        limite = Mapas(self._http).mapa("distrito", municipio=municipio).datos()
        zonas = geodataframe(self._api.zonas(capa, limite.total_bounds))
        columnas = ["zona", "geometry"]
        if zonas.empty:
            return geodataframe([], columnas)
        # Una zona puede seguir por los municipios de al lado: se queda solo lo de este
        zonas["geometry"] = zonas.make_valid()
        return zonas[columnas].clip(limite).reset_index(drop=True)


def _capa(capas, periodo, origen):
    if origen not in capas:
        raise ValueError("'origen' puede ser: rio, mar.")
    if periodo not in capas[origen]:
        raise ValueError(f"No hay periodo de {periodo} años. Hay de: "
                         f"{', '.join(map(str, capas[origen]))}.")
    return capas[origen][periodo]
