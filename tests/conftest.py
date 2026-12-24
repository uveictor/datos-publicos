"""Fuentes de mentira que contestan con respuestas reales guardadas en ficheros."""
import io
import json
import re
import zipfile
from datetime import date
from pathlib import Path
from urllib.parse import unquote

import pandas as pd
import pytest
import requests

from datos_publicos import (
    INE,
    SEPE,
    BancoEspana,
    Eurostat,
    Inundaciones,
    Mapas,
    MinisterioVivienda,
    SeguridadSocial,
)
from datos_publicos.comun.http import ClienteHTTP, NoEncontrado
from datos_publicos.ine.api import URL


def leer(fichero):
    return json.loads((Path(__file__).parent / fichero).read_text(encoding="utf-8"))


class HTTPGuardado:
    def __init__(self, carpeta):
        self.carpeta = carpeta
        self.sesion = SesionGuardada()
        self.respuestas = leer("respuestas_ine.json")
        self.peticiones = []

    def get_json(self, url, params=None, refrescar=False):
        ruta = url.removeprefix(f"{URL}/")
        self.peticiones.append((ruta, params))
        if ruta not in self.respuestas:
            raise NoEncontrado(url)
        return self.respuestas[ruta]


class SesionGuardada:
    """Sirve una encuesta inventada, a trozos, como hace la web del INE."""

    def __init__(self):
        self.zip = _encuesta()

    def get(self, url, headers, timeout):
        inicio, fin = map(int, headers["Range"].removeprefix("bytes=").split("-"))
        zip = self.zip
        respuesta = type("Respuesta", (), {})()
        respuesta.status_code = 206
        respuesta.raise_for_status = lambda: None
        respuesta.content = zip[inicio:fin + 1]
        respuesta.headers = {"Content-Range": f"bytes {inicio}-{fin}/{len(zip)}"}
        return respuesta


def _encuesta():
    """Un ZIP como los de la EPF: un ZIP por fichero y sus diseños de registro."""
    hogares = "NUMERO\tCCAA\tFACTOR\n00001\t01\t10.5\n00002\t13\t\n00003\t99\t3\n"
    miembros = "NUMERO\tEDAD\n00001\t40\n"
    diseno = [["Diseño de registro"],
              ["Variable", "Diccionario de la variable", "Tipo", "Descripción"],
              ["NUMERO", None, "A", "Número del hogar"],
              ["CCAA", "TCCAA", "A", "Comunidad\nautónoma"],
              ["FACTOR", None, "N", "Factor poblacional"]]
    tablas = [["TCCAA"], ["Código", "Descripción"], ["01", "Andalucía"], ["13", "Madrid"]]
    excel = io.BytesIO()
    with pd.ExcelWriter(excel) as libro:
        for hoja, filas in (("Diseño", diseno), ("Tablas1", tablas)):
            pd.DataFrame(filas).to_excel(libro, sheet_name=hoja, header=False, index=False)
    otro = hacer_zip({"CSV/m.tab": miembros})
    return hacer_zip({"EPFhogar.zip": hacer_zip({"CSV/h.tab": hogares}), "EPFmhogar.zip": otro,
                 "disreg_epf.zip": hacer_zip({"dr_EPFhogar_2016.xlsx": excel.getvalue()})})


def hacer_zip(ficheros):
    contenido = io.BytesIO()
    with zipfile.ZipFile(contenido, "w", zipfile.ZIP_DEFLATED) as zip:
        for nombre, datos in ficheros.items():
            zip.writestr(nombre, datos)
    return contenido.getvalue()


@pytest.fixture
def http(tmp_path):
    return HTTPGuardado(tmp_path)


@pytest.fixture
def ine(http):
    return INE(http)


class HTTPEurostat:
    def __init__(self):
        self.respuestas = leer("respuestas_eurostat.json")
        self.parametros = None

    def get_json(self, url, params=None, refrescar=False):
        self.parametros = params
        return self.respuestas["tabla"]

    def get_bytes(self, url):
        return self.respuestas["estructura" if "dataflow" in url else "indice"].encode()


@pytest.fixture
def http_eurostat():
    return HTTPEurostat()


@pytest.fixture
def eurostat(http_eurostat):
    return Eurostat(http_eurostat)


class HTTPFicheros:
    """Ficheros de verdad, recortados."""

    def __init__(self, carpeta):
        self.carpeta = Path(__file__).parent / carpeta

    def get_bytes(self, url, refrescar=False):
        fichero = self.carpeta / url.rsplit("/", 1)[1]
        if not fichero.exists():
            raise NoEncontrado(url)
        return fichero.read_bytes()


@pytest.fixture
def http_bde():
    return HTTPFicheros("respuestas_bde")


@pytest.fixture
def bde(http_bde):
    return BancoEspana(http_bde)


@pytest.fixture
def vivienda():
    return MinisterioVivienda(HTTPFicheros("respuestas_vivienda"))


@pytest.fixture
def sepe(monkeypatch):
    """Como si hoy fuera Nochebuena de 2026."""
    class Fecha(date):
        @classmethod
        def today(cls):
            return cls(2026, 12, 24)

    monkeypatch.setattr("datos_publicos.sepe.tabla.date", Fecha)
    return SEPE(HTTPFicheros("respuestas_sepe"))


class SesionPxWeb:
    """La web de la Seguridad Social, con unas tablas recortadas. Apunta lo que se le envía."""

    def __init__(self):
        self.enviado = []

    def get(self, url, timeout):
        carpeta = Path(__file__).parent / "respuestas_seguridad_social"
        id = re.search(r"/(\w+)\.[^/]*\.px/", unquote(url))
        fichero = f"{id[1]}.{'px' if 'downloadfile' in url else 'html'}" if id else (
            "indice_bases.html" if "Bases" in url else "indice.html")
        respuesta = requests.Response()
        respuesta.status_code, respuesta.url = 200, url
        respuesta._content = (carpeta / fichero).read_bytes()
        return respuesta

    def post(self, url, data, timeout):
        self.enviado.append(data)
        return self.get(url, timeout)


@pytest.fixture
def pxweb(monkeypatch):
    sesion = SesionPxWeb()
    monkeypatch.setattr("datos_publicos.seguridad_social.api.nueva_sesion", lambda: sesion)
    monkeypatch.setattr("datos_publicos.comun.http.nueva_sesion", lambda: sesion)
    return sesion


@pytest.fixture
def seguridad_social(pxweb, tmp_path):
    return SeguridadSocial(ClienteHTTP(tmp_path))


class HTTPMapas:
    """Territorios cuadrados, con las propiedades que traen los de verdad."""

    def __init__(self):
        self.peticiones = []

    def get_json(self, url, params=None, refrescar=False):
        self.peticiones.append((url, params))
        if "Nuts2json" in url:
            return self._eurostat(url)
        if url.endswith("collections"):
            return {"collections": [{"id": "s2025", "title": "Secciones_2025"},
                                    {"id": "s2026", "title": "Secciones_2026"},
                                    {"id": "c2001", "title": "Secciones_Censo_2001"}]}
        if "/items" in url:
            return {"features": [cuadrado(x, CUSEC=codigo, CUDIS=codigo[:7], CDIS="01",
                                          NMUN="Madrid")
                                 for x, codigo in ((0, "2807901000"), (0, "2807901001"),
                                                   (1, "2807901002"))]}
        # El INE da los municipios por páginas
        ultima = params["resultOffset"] > 0
        municipios = [("28079", "Madrid")] if not ultima else [("28092", "Móstoles")]
        return {"features": [cuadrado(int(ultima), cumun=c, nmun=n) for c, n in municipios],
                "properties": {"exceededTransferLimit": not ultima}}

    def _eurostat(self, url):
        if "/IC/" in url:
            lugares = [("ES704", "Fuerteventura"), ("ES705", "Gran Canaria"), ("PT300", "Madeira")]
        elif url.endswith("_0.json"):
            lugares = [("ES", "España"), ("FR", "France")]
        else:
            lugares = [("ES300", "Madrid"), ("ES531", "Eivissa y Formentera"),
                       ("ES532", "Mallorca"), ("FR101", "Paris")]
        return {"features": [cuadrado(x, 28 if "/IC/" in url else 40, id=id, na=nombre)
                             for x, (id, nombre) in enumerate(lugares)]}


def cuadrado(x, y=40, **propiedades):
    esquinas = [[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1], [x, y]]
    return {"type": "Feature", "properties": propiedades,
            "geometry": {"type": "Polygon", "coordinates": [esquinas]}}


@pytest.fixture
def http_mapas():
    return HTTPMapas()


@pytest.fixture
def mapas(http_mapas):
    pytest.importorskip("geopandas")
    return Mapas(http_mapas)


class HTTPInundaciones(HTTPMapas):
    """Una zona de 100 años que ocupa medio municipio, y nada en las demás."""

    def get_json(self, url, params=None, refrescar=False):
        if url.endswith("/wms"):
            zonas = [cuadrado(0.5, zona="Río Manzanares", estudio="ARPSI")]
            return {"features": zonas if "q100" in params["layers"] else []}
        return super().get_json(url, params, refrescar)

    def get_bytes(self, url, refrescar=False):
        self.peticiones.append((url, None))
        if "/wms" in url:
            from matplotlib import pyplot as plt
            png = io.BytesIO()
            plt.imsave(png, [[(1.0, 0.0, 0.0, 1.0)] * 4] * 4)
            return png.getvalue()
        if "INTERSECTS" in url:
            hay = "q100" in url or "q500" in url
            return b"FID,id_zona\n" + b"1,ES030\n" * hay
        return ("FID,id_municip,nom_munici,num_afe_zi\n1,28079,Madrid,10\n2,28079,Madrid,5\n"
                "3,3063,Dénia,7\n4,3022,Zaldibar,4\n").encode()


@pytest.fixture
def http_inundaciones():
    return HTTPInundaciones()


@pytest.fixture
def inundaciones(http_inundaciones):
    return Inundaciones(http_inundaciones)
