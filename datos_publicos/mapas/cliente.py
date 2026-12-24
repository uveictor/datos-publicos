"""Punto de entrada a los mapas: descargarlos, pintarlos y situar puntos."""
import warnings
from functools import partial

import pandas as pd

from ..comun.filtros import buscar_valor, en_lista
from ..comun.fuente import poner_fuente, unidad_de
from ..comun.territorio import NIVELES, provincias, territorios
from .api import ANYO_MUNICIPIOS, API, MUNICIPIOS, SECCIONES, VERSION_NUTS
from .mapa import Mapa, geodataframe

NUTS = {"pais": 0, "comunidad": 2, "provincia": 3}
# Eurostat da cada isla aparte. En España son tres provincias: Baleares, Las Palmas y Tenerife
ISLAS = {"ES531": "07", "ES532": "07", "ES533": "07", "ES704": "35", "ES705": "35",
         "ES708": "35", "ES703": "38", "ES706": "38", "ES707": "38", "ES709": "38"}
EUROGEOGRAPHICS = "Eurostat (GISCO), © EuroGeographics para los límites administrativos"
INE = "INE (www.ine.es), cartografía digitalizada de secciones censales"


class Mapas:
    def __init__(self, http=None):
        try:
            import geopandas
        except ImportError:
            raise ImportError("Los mapas necesitan geopandas y matplotlib: "
                              "pip install geopandas matplotlib") from None
        self._geopandas = geopandas
        self._api = API(http)

    def info(self, nivel=None):
        """Qué mapas hay. Con info("provincia") o info("municipio"), sus nombres y códigos."""
        if nivel == "provincia":
            return provincias()[["codigo", "nombre"]].reset_index(drop=True)
        if nivel == "municipio":
            return self._municipios()[["codigo", "nombre"]]
        return pd.DataFrame([
            ("Pintar unos datos", "pintar", "mapas.pintar(df)"),
            ("Países de Europa", "mapa", 'mapas.mapa("pais")'),
            ("Regiones de toda Europa", "mapa", 'mapas.mapa("comunidad", europa=True)'),
            ("Comunidades o provincias", "mapa", 'mapas.mapa("provincia")'),
            ("Municipios", "mapa", 'mapas.mapa("municipio", provincia="Lugo")'),
            ("Secciones censales", "mapa", 'mapas.mapa("seccion", municipio="Lugo")'),
            ("Saber dónde cae un punto", "situar", "mapas.situar(df)"),
        ], columns=["situacion", "usa", "ejemplo"])

    def mapa(self, nivel, provincia=None, municipio=None, europa=False, anyo=None):
        """Los límites de los territorios de un nivel. Se descargan con datos().

        nivel: "pais", "comunidad", "provincia", "municipio", "distrito" o
               "seccion"
        provincia: solo los municipios, distritos o secciones de una o varias. Nombre o código
        municipio: solo los distritos o secciones de uno o varios
        europa: True para las regiones o provincias de todos los países, no solo España
        anyo: el de los distritos y secciones, desde 2007. Cambian todos los años
        """
        if nivel in NUTS:
            return self._mapa_eurostat(nivel, europa or nivel == "pais")
        if nivel == "municipio":
            codigos = self._codigos(provincia, provincias(), "provincia")
            return Mapa("municipio", f"municipios {ANYO_MUNICIPIOS}", "INE", INE, MUNICIPIOS,
                        partial(self._leer_municipios, codigos))
        if nivel in ("distrito", "seccion"):
            return self._mapa_secciones(nivel, provincia, municipio, anyo)
        raise ValueError(f"No hay mapa de «{nivel}». Hay de: {', '.join(NIVELES)}.")

    def pintar(self, df, valor="valor", titulo="", unidad="", fuente=None, nivel=None,
               anyo=None, colores=None):
        """Un mapa con cada territorio del color de su dato, y la fuente debajo.

        df: lo que devuelve datos(), con un solo dato por territorio
        valor: la columna que tiene el dato
        fuente: la tabla o encuesta de la que sale, si 'df' no trae la columna 'fuente'
        nivel: si hay datos de varios, cuál se pinta. Si no, el más pequeño
        anyo: el de las secciones censales
        colores: una paleta de matplotlib, como "Greens"
        """
        if fuente is None:
            if "fuente" not in df.columns:
                raise ValueError("Falta la fuente: pasa en 'fuente' la tabla o encuesta de la "
                                 "que salen los datos, o un texto.")
            fuente = f"Fuente: {'; '.join(df['fuente'].unique())}."
        lugares = territorios(df)
        nivel = nivel or max(lugares["nivel"].dropna(), key=NIVELES.index, default=None)
        if nivel is None:
            raise ValueError("No sé de qué territorio son estos datos.")
        elegidos = lugares["nivel"] == nivel
        if not elegidos.any():
            raise ValueError(f"No hay datos por {nivel}.")
        codigos = lugares.loc[elegidos, "codigo"]
        if codigos.duplicated().any():
            raise ValueError("Hay varios datos para el mismo territorio. Deja solo uno con los "
                             "filtros de datos(), y un solo periodo con ultimos=1.")
        datos = pd.DataFrame({"codigo": codigos, "valor": df.loc[elegidos, valor]})

        europa = nivel == "pais" or (nivel in NUTS and not codigos.str.isdigit().all())
        mapa = self._mapa_de(nivel, codigos, europa, anyo)
        limites = mapa.datos()
        if nivel != "pais" and codigos.str.match(r"ES|\d").all():
            limites = limites[limites["codigo"].str.match(r"ES|\d")]
            europa = False
        faltan = datos.loc[~datos["codigo"].isin(limites["codigo"]) & datos["valor"].notna()]
        if len(faltan) and not faltan["codigo"].str.match("EU|EA").all():
            consejo = " Prueba con otro 'anyo'." if nivel in ("distrito", "seccion") else ""
            warnings.warn(f"{len(faltan)} de {len(datos)} datos no están en el mapa, como "
                          f"{', '.join(faltan['codigo'][:3])}.{consejo}", stacklevel=2)

        from .dibujo import dibujar  # aquí, porque matplotlib tarda en cargar
        grafico = dibujar(limites.merge(datos, on="codigo", how="left"), europa, titulo,
                          unidad or unidad_de(df), colores)
        return poner_fuente(grafico, fuente, mapa.cita().replace("Fuente:", "Mapa:"))

    def situar(self, df, longitud="longitud", latitud="latitud", nivel="municipio", **donde):
        """En qué territorio está cada punto. Añade las columnas 'territorio'.

        nivel y donde: como en mapa(). situar(df, nivel="seccion", municipio="Lugo")

        Los municipios y provincias tienen los límites simplificados: un punto a menos de 100
        metros de uno puede salir en el de al lado. Las secciones, no.
        """
        puntos = self._geopandas.GeoDataFrame(
            df, geometry=self._geopandas.points_from_xy(df[longitud], df[latitud]), crs=4326)
        limites = self.mapa(nivel, **donde).datos()[["codigo", "nombre", "geometry"]].rename(
            columns={"codigo": "territorio_codigo", "nombre": "territorio"})
        situados = puntos.sjoin(limites, how="left", predicate="within")
        # Justo en un límite saldría dos veces
        situados = situados[~situados.index.duplicated()]
        return situados.drop(columns=["index_right", "geometry"])

    # --- cada mapa ---

    def _mapa_de(self, nivel, codigos, europa, anyo):
        """El que hace falta para pintar esos códigos, y nada más."""
        if nivel == "municipio":
            return self.mapa(nivel, provincia=sorted(codigos.str[:2].unique()))
        if nivel in ("distrito", "seccion"):
            municipios = codigos.str[:5].unique()
            if len(municipios) == 1:
                return self.mapa(nivel, municipio=list(municipios), anyo=anyo)
            return self.mapa(nivel, provincia=sorted(codigos.str[:2].unique()), anyo=anyo)
        return self.mapa(nivel, europa=europa)

    def _mapa_eurostat(self, nivel, europa):
        detalle = "20M" if europa else "03M"
        url = self._api.url_regiones(NUTS[nivel], detalle)
        return Mapa(nivel, f"NUTS {VERSION_NUTS}", "Eurostat", EUROGEOGRAPHICS, url,
                    partial(self._leer_eurostat, nivel, europa, detalle))

    def _leer_eurostat(self, nivel, europa, detalle):
        limites = geodataframe(self._api.regiones(NUTS[nivel], detalle))
        if not europa:
            limites = limites[limites["id"].str.startswith("ES")]
        limites = limites.rename(columns={"id": "geo_codigo", "na": "geo"})
        lugares = territorios(limites)
        limites = limites.assign(codigo=lugares["codigo"], nombre=lugares["nombre"])
        if not europa:
            # Las islas se juntan en su provincia
            nombres = provincias().set_index("codigo")["nombre"]
            de_isla = limites["codigo"].map(ISLAS)
            limites = limites.assign(codigo=de_isla.fillna(limites["codigo"]),
                                     nombre=de_isla.map(nombres).fillna(limites["nombre"]))
            limites = limites.dissolve("codigo", as_index=False)
        return limites[["codigo", "nombre", "geometry"]].sort_values("codigo", ignore_index=True)

    def _leer_municipios(self, codigos):
        limites = geodataframe(self._api.municipios(codigos))
        limites = limites.rename(columns={"cumun": "codigo", "nmun": "nombre"})
        return limites[["codigo", "nombre", "geometry"]]

    def _mapa_secciones(self, nivel, provincia, municipio, anyo):
        if municipio is not None:
            columna, codigos = "CUMUN", self._codigos(municipio, self._municipios(), "municipio")
        elif provincia is not None:
            columna, codigos = "CPRO", self._codigos(provincia, provincias(), "provincia")
        else:
            raise ValueError("Hay 36.000 secciones censales en España. Di de qué 'municipio' o "
                             "'provincia' las quieres.")
        capas = self._api.anyos_de_secciones()
        anyo = anyo or max(capas)
        if anyo not in capas:
            raise ValueError(f"No hay secciones de {anyo}. Hay de: "
                             f"{', '.join(map(str, sorted(capas)))}.")
        return Mapa(nivel, f"secciones {anyo}", "INE", INE, f"{SECCIONES}/{capas[anyo]}",
                    partial(self._leer_secciones, nivel, capas[anyo], columna, codigos))

    def _leer_secciones(self, nivel, capa, columna, codigos):
        limites = geodataframe(self._api.secciones(capa, columna, codigos))
        # Los distritos vienen en la misma lista, con la sección 000
        son_distritos = limites["CUSEC"].str.endswith("000")
        if nivel == "distrito":
            limites = limites[son_distritos]
            limites = limites.assign(codigo=limites["CUDIS"],
                                     nombre=limites["NMUN"] + " distrito " + limites["CDIS"])
        else:
            limites = limites[~son_distritos]
            limites = limites.assign(
                codigo=limites["CUSEC"],
                nombre=limites["NMUN"] + " sección " + limites["CUSEC"].str[5:])
        limites = limites.rename(columns={"NMUN": "municipio"})
        return limites[["codigo", "nombre", "municipio", "geometry"]].sort_values(
            "codigo", ignore_index=True)

    def _codigos(self, elegidos, lista, tipo):
        """De «Madrid» a 28. Admite nombres, códigos y listas."""
        if elegidos is None:
            return None
        return [buscar_valor(elegido, lista, tipo)["codigo"] for elegido in en_lista(elegidos)]

    def _municipios(self):
        propiedades = [m["properties"] for m in self._api.municipios(con_limites=False)]
        return pd.DataFrame(propiedades).rename(columns={"cumun": "codigo", "nmun": "nombre"})
