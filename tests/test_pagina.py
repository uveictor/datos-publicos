"""La página web, abierta en un navegador de verdad y usada con el ratón y el teclado.

    pytest -m pagina                      # en Chromium
    pytest -m pagina --browser webkit     # en el motor de Safari. También firefox

Las fuentes son de mentira, como en las demás pruebas: ninguna pide nada a las webs oficiales.
Python para el navegador sí se descarga de internet, como al usar la página.
"""
import json
import re
import shutil
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, quote

import pandas as pd
import pytest
from conftest import HTTPEurostat, HTTPInundaciones, leer

from datos_publicos.eurostat.api import URL as EUROSTAT
from datos_publicos.ine.api import URL as INE
from datos_publicos.inundaciones.api import URL as MITECO
from datos_publicos.mapas.api import EUROSTAT as LIMITES
from datos_publicos.mapas.api import MUNICIPIOS, SECCIONES

expect = pytest.importorskip("playwright.sync_api").expect
expect.set_options(timeout=60_000)   # cargar Python y geopandas tarda
pytestmark = pytest.mark.pagina

PRUEBAS = Path(__file__).parent
WEB = PRUEBAS.parent / "web"
# Se añade a puente.py: todo lo que se pida fuera va al servidor de estas pruebas
DESVIO = """
_get = requests.Session.get
requests.Session.get = lambda sesion, url, **resto: _get(
    sesion, url if url.startswith("{aqui}") else "{aqui}/fuera/" + url, **resto)
"""


# --- las fuentes de mentira ---

def contestar(url, parametros):
    """Lo que contestaría la fuente, en JSON o en bytes. None, si no está guardado."""
    if url.startswith(INE):
        guardadas = leer("respuestas_ine.json")
        if "date" in parametros:   # así se piden las series para comprobarlas
            return serie_publicada(guardadas["DATOS_TABLA/50913"], url.rsplit("/", 1)[1])
        return guardadas.get(url.removeprefix(f"{INE}/"))
    if url.startswith(EUROSTAT):
        eurostat = HTTPEurostat()
        return eurostat.get_bytes(url) if "dataflow" in url else eurostat.get_json(url)
    if url.startswith((LIMITES, MUNICIPIOS, SECCIONES)):
        return HTTPInundaciones().get_json(url, parametros)
    if url.startswith(MITECO):
        pedir = HTTPInundaciones()
        es_imagen = parametros.get("format", "").startswith("image")
        return pedir.get_bytes(url) if es_imagen else pedir.get_json(url, parametros)
    return None


def serie_publicada(tabla, id):
    """Una serie de la tabla, con las fechas escritas en vez de en milisegundos."""
    serie = next(serie for serie in tabla if serie["COD"] == id)
    return {**serie, "Data": [
        {**dato, "Fecha": f"{pd.Timestamp(dato['Fecha'], unit='ms', tz='Europe/Madrid'):%FT%T}"}
        for dato in serie["Data"]]}


class Servidor(SimpleHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith(("/fuera/", "/secciones")):
            return super().do_GET()
        url, _, consulta = self.path.replace("/secciones", SECCIONES, 1).removeprefix(
            "/fuera/").partition("?")
        parametros = {clave: int(valor) if valor.isdigit() else valor
                      for clave, valor in parse_qsl(consulta)}
        respuesta = contestar(url, parametros)
        if not isinstance(respuesta, bytes):
            respuesta = json.dumps(respuesta).encode()
        self.send_response(404 if respuesta == b"null" else 200)
        self.send_header("Content-Length", str(len(respuesta)))
        self.end_headers()
        self.wfile.write(respuesta)

    def log_message(self, *_):
        pass


@pytest.fixture(scope="session")
def direccion(tmp_path_factory):
    """La página preparada como lo hace construir.py, pero con datos guardados."""
    sys.path.insert(0, str(WEB))
    from construir import empaquetar

    sitio = tmp_path_factory.mktemp("web") / "sitio"
    shutil.copytree(WEB / "sitio", sitio)
    empaquetar(sitio / "paquetes")
    copias = sitio / "copias"
    shutil.copytree(PRUEBAS / "respuestas_bde", copias)
    shutil.copytree(PRUEBAS / "respuestas_vivienda", copias, dirs_exist_ok=True)
    (copias / "txt").write_text(leer("respuestas_eurostat.json")["indice"], encoding="utf-8")
    (copias / "fecha.json").write_text('"2026-12-24"')

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), partial(Servidor, directory=sitio))
    aqui = f"http://localhost:{servidor.server_port}"
    with open(sitio / "puente.py", "a", encoding="utf-8") as puente:
        puente.write(DESVIO.format(aqui=aqui))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield aqui
    servidor.shutdown()


# --- la página ---

@pytest.fixture(scope="module")
def abierta(browser, direccion):
    """Una sola para todas las pruebas, porque arrancar Python tarda unos segundos."""
    pagina = browser.new_page()
    pagina.set_default_timeout(60_000)
    pagina.errores = []
    pagina.on("pageerror", lambda error: pagina.errores.append(str(error)))
    pagina.goto(direccion)
    expect(pagina.locator("#estado")).to_have_text("Listo", timeout=120_000)
    yield pagina
    pagina.close()


@pytest.fixture
def pagina(abierta):
    yield abierta
    assert abierta.errores == []


def pulsar(pagina, nombre, exacto=True):
    pagina.get_by_role("button", name=nombre, exact=exacto).first.click()


def lista(pagina, titulo):
    return pagina.locator("label", has_text=titulo).locator("select").first


def abrir_ipc(pagina):
    """Una tabla del INE, por su identificador."""
    pulsar(pagina, "INE")
    volver = pagina.get_by_role("button", name="Volver a la búsqueda")
    if volver.is_visible():
        volver.click()
    pagina.get_by_label("Qué buscas").fill("50913")
    pulsar(pagina, "Buscar")
    pulsar(pagina, "Ver datos")
    expect(pagina.locator("#resultado td").first).to_be_visible()


def columna(pagina, nombre):
    """Lo que se ve en una columna de la tabla."""
    expect(pagina.locator("#resultado td").first).to_be_visible()
    # Al título por el que se ordena se le añade una flecha
    titulos = [t.split()[0] for t in pagina.locator("#resultado th").all_inner_texts()]
    numero = titulos.index(nombre) + 1
    return pagina.locator(f"#resultado td:nth-child({numero})").all_inner_texts()


def ejecutar(pagina, codigo):
    pulsar(pagina, "Más ejemplos")
    pagina.get_by_label("Código Python").fill(codigo)
    pulsar(pagina, "Ejecutar")


# --- lo que se prueba ---

def test_de_un_tema_a_la_tabla_el_grafico_y_el_mapa(pagina):
    pulsar(pagina, "Temas")
    pulsar(pagina, "Vivienda 26")
    pulsar(pagina, "Valor tasado del metro cuadrado", exacto=False)
    pagina.locator("summary", has_text="Nivel").click()
    pagina.get_by_label("Provincia", exact=True).check()
    pulsar(pagina, "Ver datos")
    assert {"Ceuta", "Madrid"} == set(columna(pagina, "Provincia"))
    expect(pagina.locator("#resultado")).to_contain_text("Fuente: Ministerio de Vivienda")
    pulsar(pagina, "Gráfico")
    expect(pagina.locator("#resultado svg")).to_be_visible()
    pulsar(pagina, "Mapa")
    expect(pagina.locator("#resultado img")).to_be_visible()


def test_ordenar_y_descargar(pagina):
    abrir_ipc(pagina)
    pagina.get_by_title("Ordenar").filter(has_text="valor").click()
    expect(pagina.locator("[aria-sort=ascending]")).to_be_visible()
    valores = [float(v.replace(",", ".")) for v in columna(pagina, "valor")]
    assert len(valores) > 1 and valores == sorted(valores)
    with pagina.expect_download() as descarga:
        pulsar(pagina, "Descargar CSV")
    csv = Path(descarga.value.path()).read_text(encoding="utf-8-sig")
    assert len(csv.splitlines()) == len(valores) + 1


def test_comprobar_con_la_fuente_y_volver(pagina):
    abrir_ipc(pagina)
    pulsar(pagina, "Comprobar con la fuente")
    assert "coincide" in columna(pagina, "resultado")
    assert "distinto" not in columna(pagina, "resultado")
    pulsar(pagina, "Tabla")
    assert columna(pagina, "valor")


def test_juntar_datos_y_no_perderlos_al_recargar(pagina):
    abrir_ipc(pagina)
    pulsar(pagina, "Añadir a Juntar datos")
    pagina.get_by_label("Nombre de la columna").fill("inflacion")
    lista(pagina, "Territorio").select_option("pais")
    lista(pagina, "Periodo").select_option("mensual")
    pulsar(pagina, "Juntar")
    assert columna(pagina, "inflacion")
    expect(pagina.get_by_role("button", name="Descargar dataset.xlsx")).to_be_visible()
    pagina.reload()
    expect(pagina.get_by_label("Nombre de la columna")).to_have_value("inflacion")


def test_la_direccion_guarda_la_consulta(pagina):
    abrir_ipc(pagina)
    antes = columna(pagina, "valor")
    pagina.reload()
    assert columna(pagina, "valor") == antes


def test_una_direccion_no_puede_colar_codigo(pagina, direccion):
    consulta = {"fuente": "vivienda", "funcion": "tabla", "ids": ['VDP006");print("COLADO")#']}
    pagina.goto(f"{direccion}/#ver=vivienda&consulta={quote(json.dumps(consulta))}")
    expect(pagina.get_by_role("alert")).to_contain_text("no tiene la tabla")


def test_cambiar_el_codigo_a_mano(pagina):
    ejecutar(pagina, 'print("hola")\n6 * 7')
    expect(pagina.locator("#resultado")).to_contain_text("hola")
    expect(pagina.locator("#resultado")).to_contain_text("42")
    ejecutar(pagina, "x = = 2")
    expect(pagina.get_by_role("alert")).to_contain_text("línea 1")
    pulsar(pagina, "Deshacer")
    expect(pagina.locator("#editado")).to_be_hidden()


def test_el_codigo_de_los_microdatos(pagina):
    pulsar(pagina, "Microdatos")
    lista(pagina, "Operación").select_option("EPF")
    expect(pagina.get_by_label("Código Python")).to_have_value(
        re.compile(r'encuesta = ine\.encuesta\("EPF", \d{4}\)'))


def test_zonas_inundables(pagina):
    ejecutar(pagina, 'from datos_publicos import Inundaciones\nInundaciones().pintar("Madrid")')
    expect(pagina.locator("#resultado img")).to_be_visible()
