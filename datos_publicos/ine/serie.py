"""Una serie del INE: un solo dato a lo largo del tiempo, como la inflación anual."""
from datetime import date

import pandas as pd

from ..comun.fuente import ConFuente
from ..comun.territorio import territorios
from ..comun.tiempo import frecuencia
from .api import URL, ErrorINE
from .publicado import series_publicadas
from .respuesta import intervalo, ordenar


class Serie(ConFuente):
    siglas = "INE"

    def __init__(self, id, api):
        self.id = str(id)
        self.api = api
        self._ficha = None

    def __repr__(self):
        return f"Serie {self.id} del INE"

    def info(self):
        """Qué mide la serie: nombre, operación, unidad, frecuencia y variables."""
        ficha = self._leer_ficha()
        filas = [("nombre", ficha["Nombre"].strip()),
                 ("operación", ficha["Operacion"]["Nombre"]),
                 ("frecuencia", ficha["Periodicidad"]["Nombre"]),
                 ("unidad", ficha["Unidad"]["Nombre"])]
        filas += [(valor["Variable"]["Nombre"], valor["Nombre"].strip())
                  for valor in self.api.pedir("VALORES_SERIE", self.id, det=1)]
        return pd.DataFrame(filas, columns=["dato", "valor"])

    def datos(self, ultimos=None, desde=None, hasta=None, refrescar=False):
        """Descarga la serie con las mismas columnas que una tabla.

        ultimos: número de periodos más recientes
        desde, hasta: "2020", "2020-03" o "2020-03-15"
        """
        self._leer_ficha()   # avisa si la serie no existe
        # Hay que dar siempre una fecha: sin ella, el INE no devuelve nada
        parametros = {"date": intervalo(desde or 1900, hasta)}
        if ultimos:
            parametros["nult"] = ultimos
        serie = self.api.pedir("DATOS_SERIE", self.id, det=2, tip="M",
                               refrescar=refrescar, **parametros)
        df = ordenar([serie])
        if df.empty:
            raise ValueError("La serie no tiene datos en esas fechas.")
        return self._con_fuente(df)

    def nivel(self):
        """De qué territorio es la serie y cada cuánto se publica."""
        df = self.datos(ultimos=2)
        return {"territorio": territorios(df)["nivel"].iloc[0], "tiempo": frecuencia(df)}

    def origen(self):
        """Fuente, dirección y fecha de consulta, para citar los datos."""
        return {"fuente": "INE (www.ine.es)",
                "tipo": "serie", "id": self.id, "nombre": self._leer_ficha()["Nombre"].strip(),
                "url": f"{URL}/DATOS_SERIE/{self.id}",
                "consultado": date.today().isoformat()}

    def publicado(self, filas):
        variables = self.info()["dato"].iloc[4:]   # antes van el nombre, la operación...
        return series_publicadas(filas, self.api, variables)

    def _leer_ficha(self):
        if self._ficha is None:
            self._ficha = self.api.pedir("SERIE", self.id, det=2)
            if not self._ficha:
                raise ErrorINE(f"El INE no tiene la serie {self.id}.")
        return self._ficha
