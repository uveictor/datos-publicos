"""Descargas con copia local, para no repetir peticiones."""
import hashlib
import json
import time
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

CARPETA_CACHE = Path.home() / ".cache" / "datos_publicos"


class NoEncontrado(Exception):
    """La dirección pedida no existe."""


class Incompleto(Exception):
    """La web ha contestado con solo un trozo del fichero."""


def nueva_sesion():
    # Reintenta solo los fallos pasajeros. El 500 no: el INE lo devuelve
    # cuando la petición está mal, y repetirla no la arregla.
    reintentos = Retry(total=3, backoff_factor=1, status_forcelist=(429, 502, 503, 504))
    sesion = requests.Session()
    sesion.mount("https://", HTTPAdapter(max_retries=reintentos))
    return sesion


class ClienteHTTP:
    """Pide datos y guarda cada respuesta. Pasado un día, la vuelve a pedir."""

    def __init__(self, carpeta=CARPETA_CACHE, dias=1):
        self.carpeta = Path(carpeta)
        self.dias = dias
        self.sesion = nueva_sesion()

    def get_json(self, url, params=None, refrescar=False):
        clave = json.dumps([url, params], sort_keys=True)
        fichero = self.carpeta / f"{hashlib.sha256(clave.encode()).hexdigest()}.json"
        if not refrescar and self._es_reciente(fichero):
            return json.loads(fichero.read_text(encoding="utf-8"))

        respuesta = self.sesion.get(url, params=params, timeout=90)
        if respuesta.status_code == 404:
            raise NoEncontrado(url)
        respuesta.raise_for_status()
        # Cuando no hay nada que devolver, el INE responde con un texto vacío
        datos = respuesta.json() if respuesta.text.strip() else []

        self.carpeta.mkdir(parents=True, exist_ok=True)
        fichero.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
        return datos

    def get_bytes(self, url, refrescar=False):
        """Un fichero cualquiera, tal cual."""
        def pedir():
            respuesta = self.sesion.get(url, timeout=90)
            if respuesta.status_code == 404:
                raise NoEncontrado(url)
            respuesta.raise_for_status()
            if respuesta.status_code == 206:
                # El SEPE a veces repite a todos el trozo que le ha pedido otro
                raise Incompleto(f"La web solo ha dado un trozo de {url}. Suele arreglarse solo: "
                                 "prueba dentro de diez minutos.")
            return respuesta.content
        return self.recordar(url, pedir, refrescar)

    def recordar(self, clave, pedir, refrescar=False):
        """Lo que devuelva pedir(), que se guarda. Para lo que no se baja con una dirección."""
        fichero = self.carpeta / hashlib.sha256(clave.encode()).hexdigest()
        if refrescar or not self._es_reciente(fichero):
            contenido = pedir()
            self.carpeta.mkdir(parents=True, exist_ok=True)
            fichero.write_bytes(contenido)
        return fichero.read_bytes()

    def _es_reciente(self, fichero):
        if not fichero.exists():
            return False
        return time.time() - fichero.stat().st_mtime < self.dias * 24 * 3600
