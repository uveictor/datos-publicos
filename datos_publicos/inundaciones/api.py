"""Pide las zonas inundables al Ministerio. Es el único sitio que conoce su dirección.

Son las del Sistema Nacional de Cartografía de Zonas Inundables (SNCZI):
https://www.miteco.gob.es/es/cartografia-y-sig/ide/descargas/agua/zi-lamina.html
"""
import io
from urllib.parse import urlencode

import pandas as pd

from ..comun.http import ClienteHTTP

URL = "https://gis.miteco.gob.es/geoserver"
# Cada cuántos años se espera, de media, una inundación que llegue hasta ahí
ZONAS = {"rio": {10: "agua:Zi_laminas_q10", 50: "agua:Zi_laminas_q50",
                 100: "agua:Zi_laminas_q100", 500: "agua:Zi_laminas_q500"},
         "mar": {100: "costas:zim_laminas_q100", 500: "costas:zim_laminas_q500"}}
POBLACION = {"rio": {10: "agua:Zif_poblacion_afect_q10", 100: "agua:Zif_riesgo_pob_q100",
                     500: "agua:Zif_riesgo_pob_q500"},
             "mar": {100: "costas:zim_poblacion_afect_q100",
                     500: "costas:zim_poblacion_afect_q500"}}
# La misma columna, los habitantes de cada zona, no se llama igual en las dos
HABITANTES = {"rio": "num_afe_zi", "mar": "num_hab_zi"}


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def zonas(self, capa, marco):
        """Los límites de las que tocan un rectángulo: (oeste, sur, este, norte), en grados.

        Se piden como si fueran un dibujo de 3.000 puntos de lado. Así llegan recortadas y sin
        más detalle del que se ve; enteras ocupan cien veces más.
        """
        return self.http.get_json(f"{URL}/wms", self._dibujo(
            capa, marco, "EPSG:4326", 3000, 3000, "application/json;type=geojson"))["features"]

    def imagen(self, capa, marco, proyeccion, ancho, alto):
        """Un dibujo de las zonas en PNG, transparente donde no hay."""
        parametros = self._dibujo(capa, marco, proyeccion, ancho, alto, "image/png")
        return self.http.get_bytes(f"{URL}/wms?{urlencode(parametros)}&transparent=true")

    def _dibujo(self, capa, marco, proyeccion, ancho, alto, formato):
        return {"service": "WMS", "version": "1.1.1", "request": "GetMap", "layers": capa,
                "styles": "", "srs": proyeccion, "width": ancho, "height": alto,
                "bbox": ",".join(f"{lado:.5f}" for lado in marco), "format": formato}

    def hay_zona_en(self, capa, longitud, latitud):
        punto = f"SRID=4326;POINT({longitud} {latitud})"
        return not self._tabla(capa, "id_zona", CQL_FILTER=f"INTERSECTS(shape,{punto})").empty

    def poblacion(self, capa, origen):
        """Una fila por zona habitada, con sus habitantes y su municipio."""
        habitantes = HABITANTES[origen]
        df = self._tabla(capa, f"id_municip,nom_munici,{habitantes}")
        return df.rename(columns={habitantes: "habitantes"}).astype({"habitantes": int})

    def _tabla(self, capa, columnas, **filtros):
        """Los datos de una capa sin sus límites, que es lo que más ocupa."""
        parametros = urlencode({
            "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": capa,
            "propertyName": columnas, "outputFormat": "csv", **filtros})
        return pd.read_csv(io.BytesIO(self.http.get_bytes(f"{URL}/wfs?{parametros}")), dtype=str)
