"""Prepara la web en web/_sitio, lista para abrirla aquí o para publicarla.

    python web/construir.py            # la prepara para publicarla
    python web/construir.py --abrir    # la prepara y la abre en el navegador, solo para ti

Copia los ficheros que el navegador no puede pedir por su cuenta, porque su web no lo
permite: los del Banco de España, los del Ministerio de Vivienda y el índice de Eurostat. Las
secciones censales del INE son demasiadas para copiarlas: con --abrir, este servidor se las pide.

En la que se publica no van las series que el Banco de España toma de empresas, como el euríbor:
el Banco puede enseñarlas, pero no da permiso para volver a publicarlas.
"""
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

WEB = Path(__file__).parent
REPO = WEB.parent
SITIO = WEB / "_sitio"
PUERTO = 8000
sys.path[:0] = [str(REPO), str(WEB / "sitio")]

from puente import es_de_empresa  # noqa: E402

from datos_publicos.banco_espana.api import API as BDE  # noqa: E402
from datos_publicos.banco_espana.api import ErrorBancoEspana  # noqa: E402
from datos_publicos.comun.http import ClienteHTTP  # noqa: E402
from datos_publicos.eurostat.api import API as EUROSTAT  # noqa: E402
from datos_publicos.mapas.api import SECCIONES  # noqa: E402
from datos_publicos.ministerio_vivienda import MinisterioVivienda  # noqa: E402
from datos_publicos.ministerio_vivienda.api import API as VIVIENDA  # noqa: E402


class ConCopia(ClienteHTTP):
    """Deja además en una carpeta cada fichero que descarga."""

    def __init__(self, destino):
        super().__init__()
        self.destino = destino

    def get_bytes(self, url, refrescar=False):
        contenido = super().get_bytes(url, refrescar)
        (self.destino / nombre_de_copia(url)).write_bytes(contenido)
        return contenido


def nombre_de_copia(url):
    """'https://.../csv/tc_1_1.csv' -> 'tc_1_1.csv'. Igual que en puente.py."""
    return url.split("?")[0].rsplit("/", 1)[-1]


def copiar_fuentes(destino, publicar):
    destino.mkdir(parents=True)
    http = ConCopia(destino)
    EUROSTAT(http).indice()
    vivienda = VIVIENDA(http)
    for id in MinisterioVivienda().tablas()["id"]:
        vivienda.tabla(id)
    bde = BDE(http)

    def copiar(tabla):
        try:
            bde.cuadro(tabla)
        except ErrorBancoEspana:
            return tabla   # está en el catálogo, pero no en la web

    catalogo = bde.catalogo()
    with ThreadPoolExecutor(8) as hilos:
        faltan = [t for t in hilos.map(copiar, catalogo["tabla"].unique()) if t]
    if publicar:
        de_empresas = set(catalogo.loc[catalogo.apply(es_de_empresa, axis=1), "id"])
        # El catálogo se deja entero: dice qué series hay, pero no sus datos
        for cuadro in destino.glob("*.csv"):
            if re.match("(be|si|ti|tc|pb)_?\\d", cuadro.name):
                quitar_series(cuadro, de_empresas)
    (destino / "fecha.json").write_text(json.dumps(date.today().isoformat()))
    if faltan:
        print(f"El Banco de España anuncia, pero no publica: {', '.join(faltan)}")


def quitar_series(fichero, ids):
    """Quita unas columnas de un cuadro. En la primera fila están los identificadores."""
    # latin-1 deja cada byte como estaba, y estos ficheros mezclan dos codificaciones
    with fichero.open(encoding="latin-1", newline="") as abierto:
        filas = list(csv.reader(abierto))
    quedan = [n for n, id in enumerate(filas[0]) if id not in ids]
    if len(quedan) == len(filas[0]):
        return
    with fichero.open("w", encoding="latin-1", newline="") as abierto:
        csv.writer(abierto).writerows([[fila[n] for n in quedan if n < len(fila)]
                                       for fila in filas])


def empaquetar(destino):
    """La librería, y openpyxl, que no viene con el Python del navegador."""
    destino.mkdir(parents=True)
    pip = [sys.executable, "-m", "pip", "--quiet", "--disable-pip-version-check"]
    # En una copia, porque pip deja restos en la carpeta de la que construye
    with tempfile.TemporaryDirectory() as copia:
        shutil.copytree(REPO / "datos_publicos", Path(copia) / "datos_publicos")
        for fichero in ("pyproject.toml", "README.md", "LICENSE"):
            shutil.copy(REPO / fichero, copia)
        subprocess.run([*pip, "wheel", "--no-deps", "-w", destino, copia], check=True)
    subprocess.run([*pip, "wheel", "--no-deps", "-w", destino, "openpyxl", "et_xmlfile"],
                   check=True)
    nombres = sorted(fichero.name for fichero in destino.glob("*.whl"))
    (destino / "lista.json").write_text(json.dumps(nombres))


def construir(publicar):
    if SITIO.exists():
        shutil.rmtree(SITIO)
    shutil.copytree(WEB / "sitio", SITIO, ignore=shutil.ignore_patterns("__pycache__"))
    print("Preparando la librería...")
    empaquetar(SITIO / "paquetes")
    print("Copiando lo que no se puede pedir desde el navegador. Tarda un minuto o dos...")
    copiar_fuentes(SITIO / "copias", publicar)
    print(f"Lista en {SITIO}")


class Servidor(SimpleHTTPRequestHandler):
    """Da los ficheros de la página y le pasa las secciones censales, que pide él al INE."""

    def do_GET(self):
        if not self.path.startswith("/secciones"):
            return super().do_GET()
        # Solo sirve para esa dirección: lo que se añade va siempre detrás
        respuesta = requests.get(SECCIONES + self.path.removeprefix("/secciones"), timeout=90)
        self.send_response(respuesta.status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(respuesta.content)))
        self.end_headers()
        self.wfile.write(respuesta.content)

    def log_message(self, *_):
        pass   # sin una línea en la Terminal por cada fichero


def abrir():
    servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO), partial(Servidor, directory=SITIO))
    direccion = f"http://localhost:{PUERTO}"
    print(f"Abierta en {direccion}. Para cerrarla, Ctrl+C.")
    webbrowser.open(direccion)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    solo_aqui = "--abrir" in sys.argv
    construir(publicar=not solo_aqui)
    if solo_aqui:
        abrir()
