"""Descarga los límites de los territorios. Es el único sitio que conoce las direcciones.

Los países, regiones y provincias son de Eurostat: https://github.com/eurostat/Nuts2json
Los municipios y las secciones censales, del INE: https://www.ine.es/uc/1dIJtjmE
"""
from ..comun.http import ClienteHTTP

EUROSTAT = "https://raw.githubusercontent.com/eurostat/Nuts2json/master/pub/v2"
VERSION_NUTS = 2024
# Los límites municipales que usa el INE en sus mapas del censo. Cada año publica otros
ANYO_MUNICIPIOS = 2026
MUNICIPIOS = ("https://www.ine.es/servergis/rest/services/Hosted/"
              "Censo_2026__N%C3%BAmero_de_personas/FeatureServer/0/query")
SECCIONES = "https://www.ine.es/geoserver/ogc/features/v1/collections"
GRADOS = "4326"   # longitud y latitud


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def regiones(self, nivel, detalle):
        """nivel: 0 países, 2 comunidades, 3 provincias. detalle: "03M" (mucho) o "20M"."""
        regiones = self.http.get_json(self.url_regiones(nivel, detalle))["features"]
        # Canarias va en un fichero aparte, en el que también está Madeira
        islas = self.http.get_json(self.url_regiones(nivel, detalle, "IC/"))["features"]
        return regiones + islas if nivel else regiones

    def url_regiones(self, nivel, detalle, zona=""):
        return f"{EUROSTAT}/{VERSION_NUTS}/{zona}{GRADOS}/{detalle}/nutsrg_{nivel}.json"

    def municipios(self, provincias=None, con_limites=True):
        """Los de unas provincias, por su código, o los de toda España."""
        parametros = {
            "where": _filtro("cpro", provincias) if provincias else "1=1",
            "outFields": "cumun,nmun,cpro", "orderByFields": "cumun",
            "returnGeometry": str(con_limites).lower(), "outSR": GRADOS, "f": "geojson",
            # Quita los puntos que se apartan menos de 50 metros. Sin esto ocupa 20 veces más
            "maxAllowableOffset": 0.0005, "geometryPrecision": 5}
        municipios = []
        while True:   # el INE los da de 2.000 en 2.000
            pagina = self.http.get_json(MUNICIPIOS,
                                        {**parametros, "resultOffset": len(municipios)})
            municipios += pagina["features"]
            if not pagina["properties"]["exceededTransferLimit"]:
                return municipios

    def anyos_de_secciones(self):
        """{año: nombre de la capa}"""
        capas = self.http.get_json(SECCIONES, {"f": "application/json"})["collections"]
        return {int(capa["title"][-4:]): capa["id"] for capa in capas
                if capa["title"].startswith("Secciones_2")}

    def secciones(self, capa, columna, codigos):
        """columna: CPRO para pedirlas por provincia o CUMUN por municipio."""
        return self.http.get_json(f"{SECCIONES}/{capa}/items", {
            "f": "application/geo+json", "limit": 50_000,
            "filter-lang": "cql-text", "filter": _filtro(columna, codigos)})["features"]


def _filtro(columna, codigos):
    lista = ",".join(f"'{codigo}'" for codigo in codigos)
    return f"{columna} IN ({lista})"
