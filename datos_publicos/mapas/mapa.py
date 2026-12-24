"""Un mapa: los límites de unos territorios, listos para geopandas."""
from datetime import date

from ..comun.fuente import ConFuente


class Mapa(ConFuente):
    def __init__(self, nivel, id, siglas, titular, url, leer):
        """titular: a quién hay que citar
        leer: función que descarga los límites
        """
        self.nivel_territorial = nivel
        self.id = id
        self.siglas = siglas
        self.titular = titular
        self.url = url
        self._leer = leer

    def __repr__(self):
        return f"Mapa por {self.nivel_territorial}, de {self.siglas}"

    def info(self):
        """Los territorios que tiene, sin sus límites."""
        return self.datos().drop(columns=["geometry", "fuente"])

    def datos(self):
        """Un GeoDataFrame con una fila por territorio, en longitud y latitud."""
        return self._con_fuente(self._leer())

    def nivel(self):
        return {"territorio": self.nivel_territorial, "variable": "codigo", "tiempo": ""}

    def origen(self):
        """Fuente, dirección y fecha de consulta, para citar el mapa."""
        return {"fuente": self.titular, "tipo": "mapa", "id": self.id, "nombre": "",
                "url": self.url, "consultado": date.today().isoformat()}


def geodataframe(territorios, columnas=None):
    """De los límites tal como llegan a una tabla de geopandas."""
    import geopandas  # aquí, porque es opcional
    if not territorios:
        return geopandas.GeoDataFrame(columns=columnas or ["geometry"], geometry="geometry",
                                      crs=4326)
    return geopandas.GeoDataFrame.from_features(territorios, crs=4326)
