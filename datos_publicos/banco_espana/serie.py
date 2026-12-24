"""Una serie del Banco de España, o un cuadro entero. Se usan igual que en el INE."""
from datetime import date

import pandas as pd

from ..comun.filtros import en_lista
from ..comun.fuente import ConFuente
from .api import FRECUENCIAS, URL, ErrorBancoEspana

MESES = "ENE FEB MAR ABR MAY JUN JUL AGO SEP OCT NOV DIC".split()


class Serie(ConFuente):
    siglas = "Banco de España"

    def __init__(self, ficha, api):
        """ficha: la fila del catálogo"""
        self.id = ficha["id"]
        self.ficha = ficha
        self.api = api

    def __repr__(self):
        return f"Serie {self.id} del Banco de España: {self.ficha['nombre']}"

    def info(self):
        """Qué mide la serie, su unidad, cada cuánto sale y quién la elabora."""
        datos = self.ficha.drop(["publicacion", "datos"])
        return pd.DataFrame({"dato": datos.index, "valor": datos.values})

    def datos(self, ultimos=None, desde=None, hasta=None, refrescar=False):
        """Descarga la serie, con una fila por periodo.

        ultimos: número de periodos más recientes
        desde, hasta: "2020", "2020-03" o "2020-03-15"
        """
        cuadro = self.api.cuadro(self.ficha["tabla"], refrescar)
        return self._con_fuente(ordenar(cuadro, self.ficha, ultimos, desde, hasta))

    def publicado(self, filas):
        return _por_api(filas, self.api)

    def nivel(self):
        """Cada cuánto se publica. El territorio, si no es España, va en el nombre."""
        return {"territorio": "", "tiempo": self.ficha["frecuencia"]}

    def origen(self):
        """Fuente, dirección y fecha de consulta, para citar los datos."""
        nombre, autor = self.ficha["nombre"], self.ficha["fuente"]
        # El Banco publica también datos del INE, de Eurostat o del BCE
        if autor and autor.lower() != "banco de españa":
            nombre = f"{nombre.rstrip('.')} (elaborado por: {autor})"
        return {"fuente": "Banco de España (www.bde.es)", "tipo": "serie", "id": self.id,
                "nombre": nombre, "url": f"{URL}/{self.ficha['tabla'].lower()}.csv",
                "consultado": date.today().isoformat()}


class Cuadro(ConFuente):
    """Las series que el Banco publica juntas, en un mismo cuadro."""

    siglas = "Banco de España"

    def __init__(self, id, series, api):
        """series: las filas del catálogo que están en el cuadro"""
        self.id = id
        self.series = series
        self.api = api

    def __repr__(self):
        return f"Cuadro {self.id} del Banco de España, con {len(self.series)} series"

    def info(self):
        """Las series que tiene."""
        return self.series[["id", "nombre", "unidad", "frecuencia", "desde", "hasta"]]

    def datos(self, series=None, ultimos=None, desde=None, hasta=None, refrescar=False):
        """Descarga el cuadro, con una fila por serie y periodo.

        series: solo esas, por su identificador
        """
        fichas = self.series
        if series is not None:
            fichas = fichas[fichas["id"].isin(en_lista(series))]
        if fichas.empty:
            raise ValueError(f"El cuadro {self.id} no tiene esas series. Míralas con info().")
        cuadro = self.api.cuadro(self.id, refrescar)
        partes = []
        for _, ficha in fichas.iterrows():
            try:
                partes.append(ordenar(cuadro, ficha, ultimos, desde, hasta))
            except ValueError:
                continue   # unas series acaban antes que otras
        if not partes:
            raise ValueError("No hay datos en esas fechas.")
        return self._con_fuente(pd.concat(partes, ignore_index=True))

    def publicado(self, filas):
        return _por_api(filas, self.api)

    def nivel(self):
        """Cada cuánto se publica la serie más frecuente del cuadro."""
        hay = set(self.series["frecuencia"])
        return {"territorio": "", "tiempo": next(f for f in FRECUENCIAS.values() if f in hay)}

    def origen(self):
        """Fuente, dirección y fecha de consulta, para citar los datos."""
        return {"fuente": "Banco de España (www.bde.es)", "tipo": "cuadro", "id": self.id,
                "nombre": "", "url": f"{URL}/{self.id.lower()}.csv",
                "consultado": date.today().isoformat()}


def ordenar(cuadro, ficha, ultimos=None, desde=None, hasta=None):
    """De la columna de un cuadro a una fila por dato."""
    if ficha["id"] not in cuadro.columns:
        raise ValueError(f"El Banco de España anuncia la serie {ficha['id']}, pero no pone sus "
                         "datos en la web.")
    # '_' y '...' son huecos
    valores = pd.to_numeric(cuadro[ficha["id"]], errors="coerce").dropna()
    fechas, periodos = _leer_periodos(valores.index, ficha["frecuencia"])
    df = pd.DataFrame({"fecha": fechas, "periodo": periodos, "nombre": ficha["nombre"],
                       "valor": valores.to_numpy(), "unidad": ficha["unidad"],
                       "serie_id": ficha["id"]})
    if desde:
        df = df[df["fecha"] >= pd.Period(str(desde)).start_time]
    if hasta:
        df = df[df["fecha"] <= pd.Period(str(hasta)).end_time]
    if ultimos:
        df = df.tail(ultimos)
    if df.empty:
        raise ValueError(f"La serie {ficha['id']} no tiene datos en esas fechas.")
    return df.reset_index(drop=True)


def _por_api(filas, api):
    """Cada fila, buscada en la API del Banco en lugar de en sus ficheros."""
    encontradas = []
    for id, suyas in filas.groupby("serie_id"):
        diaria = suyas["periodo"].str.fullmatch(r"\d{4}-\d\d-\d\d").all()
        try:
            url, serie = api.serie_por_api(id, diaria)
        except ErrorBancoEspana:
            continue
        valores = {fecha[:10]: valor for fecha, valor in zip(serie["fechas"], serie["valores"])}
        margen = 0.5 / 10 ** serie["decimales"]
        encontradas += [(indice, valores[f"{fecha:%Y-%m-%d}"], margen, url)
                        for indice, fecha in suyas["fecha"].items()
                        if f"{fecha:%Y-%m-%d}" in valores]
    return pd.DataFrame(encontradas, columns=["indice", "publicado", "margen", "ver_en"]
                        ).set_index("indice")


def _leer_periodos(textos, frecuencia):
    """'SEP 2026' es septiembre en una serie mensual y el tercer trimestre en una trimestral."""
    fechas, periodos = [], []
    for texto in textos:
        *dia_y_mes, anyo = texto.split()
        anyo = int(anyo)
        mes = MESES.index(dia_y_mes[-1]) + 1 if dia_y_mes else 1
        dia = int(dia_y_mes[0]) if len(dia_y_mes) == 2 else 1
        if frecuencia == "diario":
            periodos.append(f"{anyo}-{mes:02}-{dia:02}")
        elif frecuencia == "mensual":
            periodos.append(f"{anyo}M{mes:02}")
        elif frecuencia == "anual":
            mes = 1
            periodos.append(str(anyo))
        else:
            # El Banco nombra el periodo por su último mes, y aquí se usa el primero
            meses, letra = (3, "T") if frecuencia == "trimestral" else (6, "S")
            numero = (mes - 1) // meses + 1
            mes = meses * (numero - 1) + 1
            periodos.append(f"{anyo}{letra}{numero}")
        fechas.append(pd.Timestamp(anyo, mes, dia))
    return pd.DatetimeIndex(fechas), periodos
