"""El puente entre la web y la librería. La página en sí se prueba en test_pagina.py."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

import datos_publicos
from datos_publicos import SeguridadSocial, auditoria
from datos_publicos.banco_espana import serie as series_bde
from datos_publicos.banco_espana.api import URL
from datos_publicos.comun import varias
from datos_publicos.comun.http import ClienteHTTP
from datos_publicos.ine import encuesta, publicado
from datos_publicos.inundaciones import cliente as inundaciones
from datos_publicos.mapas.api import SECCIONES
from datos_publicos.ministerio_vivienda.api import URL as URL_VIVIENDA
from datos_publicos.seguridad_social import api as seguridad_social

WEB = Path(__file__).parent.parent / "web"
sys.path[:0] = [str(WEB), str(WEB / "sitio")]
import construir  # noqa: E402
import puente  # noqa: E402


@pytest.fixture
def web(monkeypatch, tmp_path, ine, eurostat, bde):
    """La página, con las fuentes de mentira."""
    monkeypatch.chdir(tmp_path)
    for nombre, fuente in (("INE", ine), ("Eurostat", eurostat), ("BancoEspana", bde)):
        monkeypatch.setattr(datos_publicos, nombre, lambda fuente=fuente: fuente)
    return lambda funcion, *argumentos: json.loads(
        puente.atender(json.dumps([funcion, argumentos])))


def test_enseña_la_ultima_linea(web):
    respuesta = web("ejecutar", 'print("hola")\nx = 2\nx + 1')["bien"]
    assert (respuesta["texto"], respuesta["impreso"]) == ("3", "hola\n")


def test_una_tabla_con_su_cita_y_su_descarga(web):
    respuesta = web("ejecutar", """
from datos_publicos import BancoEspana
bde = BancoEspana()
serie = bde.serie(bde.series()["id"][0])
serie.datos(ultimos=3)
""")["bien"]
    assert respuesta["filas"] == 3 and respuesta["grafico"]["tipo"] == "lineas"
    assert respuesta["citas"][0].startswith("Fuente: Banco de España")
    assert web("descargar")["bien"]["texto"].startswith("\ufefffecha,periodo")


def test_los_errores_llegan_con_su_mensaje(web):
    assert "línea 2" in web("ejecutar", "x = 1\nx = = 2")["mal"]
    assert "No conozco la operación" in web("de_un_tema", "ine", "no existe")["mal"]


def test_ofrece_los_ficheros_que_deja_el_codigo(web):
    respuesta = web("ejecutar", 'open("a.txt", "w").write("hola")')["bien"]
    assert [f["nombre"] for f in respuesta["ficheros"]] == ["a.txt"]


def test_buscar_da_lo_que_hay_que_abrir(web):
    encontrados = web("buscar", "ine", "paro por provincias")["bien"]
    assert {"tabla", "tablas", "encuestas"} <= {e["funcion"] for e in encontrados}
    assert next(e["id"] for e in encontrados if e["funcion"] == "tabla").isdigit()


def test_los_nombres_repetidos_se_piden_por_su_id():
    valores = pd.DataFrame({"id": [1, 2, 3], "nombre": ["Total", "total", "Mujeres"],
                            "codigo": ["a", "b", None]})
    assert puente.como_se_escriben(valores) == [
        ["Total", 1, "a"], ["total", 2, "b"], ["Mujeres", "Mujeres", ""]]


def test_grafico_de_lineas_no_mezcla_unidades_ni_pasa_de_ocho():
    df = pd.DataFrame([{"fecha": pd.Timestamp(anyo, 1, 1), "periodo": str(anyo), "valor": n,
                        "lugar": f"L{n}", "otro": None if n else "x", "unidad": unidad}
                       for unidad in ("Personas", "%") for n in range(10) for anyo in (2024, 2025)])
    grafico = puente.grafico(df)
    assert len(grafico["lineas"]) == 8 and grafico["unidad"] == "Personas"
    assert "Personas" in grafico["nota"] and "8 de 10" in grafico["nota"]


def test_grafico_de_barras_si_hay_una_sola_fecha():
    df = pd.DataFrame({"fecha": pd.Timestamp(2025, 1, 1), "periodo": "2025",
                       "sexo": ["H", "M"], "valor": [1, 2]})
    assert puente.grafico(df)["barras"] == [["H", 1.0], ["M", 2.0]]


def test_quita_de_en_medio_lo_que_no_cambia(web):
    respuesta = web("ejecutar", """
import pandas as pd
pd.DataFrame({"sexo": ["M", "H"], "unidad": "Personas", "nota": None, "valor": 5})
""")["bien"]
    assert respuesta["iguales"] == {"unidad": "Personas", "nota": ""}


def test_ordena_la_tabla_entera_y_asi_se_descarga(web):
    web("ejecutar", 'import pandas as pd\npd.DataFrame({"valor": range(600)})')
    assert web("ordenar", "datos", "valor", True)["bien"][0] == [599]
    assert web("descargar")["bien"]["texto"].split()[1] == "599"


def test_comprobar_no_pierde_los_datos(web):
    web("ejecutar", 'import pandas as pd\npd.DataFrame({"valor": [1]})')
    codigo = 'import pandas as pd\npd.DataFrame({"resultado": ["coincide"]}, index=[7])'
    respuesta = web("ejecutar", codigo, "auditoria")
    assert respuesta["bien"]["columnas"] == ["numero", "resultado"]
    assert "valor" in web("descargar", "datos")["bien"]["texto"]
    assert "coincide" in web("descargar", "auditoria")["bien"]["texto"]


def test_los_temas_llevan_a_una_fuente_de_la_pagina(web):
    temas = web("por_temas")["bien"]
    datos = [dato for lista in temas.values() for dato in lista]
    assert "vivienda" in temas and all(d["nombre"] and d["id"] for d in datos)
    assert {d["fuente"] for d in datos} <= {*puente.FUENTES, "inundaciones", "seguridad_social"}


def test_las_fuentes_con_pocas_tablas_las_enseñan_todas(web):
    assert [t["id"] for t in web("todas", "sepe")["bien"]] == ["paro", "contratos"]
    assert "VDP006" in [t["id"] for t in web("todas", "vivienda")["bien"]]


@pytest.fixture
def navegador(monkeypatch):
    """Deja instalar el puente y lo deshace al acabar. Da las direcciones que se piden."""
    pedidas = []
    monkeypatch.setattr(ClienteHTTP, "get_bytes", lambda self, url, r=False: pedidas.append(url))
    monkeypatch.setattr(ClienteHTTP, "get_json",
                        lambda self, url, params=None, r=False: pedidas.append(url))
    monkeypatch.setattr(auditoria, "FUENTES", dict(auditoria.FUENTES))
    for modulo in (varias, publicado, inundaciones):
        monkeypatch.setattr(modulo, "ThreadPoolExecutor", modulo.ThreadPoolExecutor)
    monkeypatch.setattr(encuesta, "abrir_zip", encuesta.abrir_zip)
    monkeypatch.setattr(seguridad_social, "_enviar", seguridad_social._enviar)
    monkeypatch.setattr(series_bde, "ordenar", series_bde.ordenar)
    for nombre in puente.FUENTES.values():
        monkeypatch.setattr(datos_publicos, nombre, getattr(datos_publicos, nombre))
    return pedidas


def test_en_el_navegador_usa_las_copias_y_no_hay_microdatos(navegador):
    puente.instalar("http://web/copias")
    for url in (f"{URL}/tc_1_1.csv", f"{URL_VIVIENDA}/VDP006_01.csv", "https://www.ine.es/a.csv"):
        ClienteHTTP().get_bytes(url)
    assert navegador == ["http://web/copias/tc_1_1.csv", "http://web/copias/VDP006_01.csv",
                         "https://www.ine.es/a.csv"]
    with publicado.ThreadPoolExecutor(4) as hilos:
        assert list(hilos.map(str, [1, 2])) == ["1", "2"]
    with pytest.raises(ValueError, match="en tu ordenador"):
        encuesta.abrir_zip("", None)


def test_la_seguridad_social_avisa(navegador, tmp_path):
    puente.instalar("http://web/copias")
    with pytest.raises(ValueError, match="en tu ordenador"):
        SeguridadSocial(ClienteHTTP(tmp_path)).tabla("03m")


def test_la_pagina_publicada_no_lleva_series_de_empresas(navegador, bde, tmp_path):
    guardado = Path(__file__).parent / "respuestas_bde" / "be0115.csv"
    cuadro = tmp_path / guardado.name
    cuadro.write_bytes(guardado.read_bytes())
    construir.quitar_series(cuadro, {"OTRA"})
    assert cuadro.read_bytes() == guardado.read_bytes()
    euribor = bde.serie("D_1NBAF472")
    assert puente.es_de_empresa(euribor.ficha)
    assert not puente.es_de_empresa(bde.serie("DTCCBCEUSDEUR.B").ficha)
    construir.quitar_series(cuadro, {"D_1NBAF472"})
    assert b"D_1NBAF472" not in cuadro.read_bytes() and b"SEP 2023" in cuadro.read_bytes()

    puente.instalar("http://web/copias")
    assert len(euribor.datos(ultimos=2)) == 2           # con el cuadro entero, como siempre
    bde._api.http.carpeta = tmp_path
    with pytest.raises(ValueError, match="EMMI.*en tu ordenador"):
        euribor.datos()


def test_las_secciones_se_piden_al_servidor_de_la_pagina(navegador):
    puente.instalar("http://web/copias", "http://web")
    ClienteHTTP().get_json(f"{SECCIONES}/algo")
    assert navegador == ["http://web/secciones/algo"]


def test_sin_servidor_avisa_de_que_no_hay_secciones(navegador):
    puente.instalar("http://web/copias")
    with pytest.raises(ValueError, match="en tu ordenador"):
        ClienteHTTP().get_json(f"{SECCIONES}/algo")


@pytest.mark.parametrize("sistema", ["EPSG:3035", "EPSG:25830", "EPSG:4083", "EPSG:3857"])
def test_proyecta_igual_que_pyproj(sistema):
    pyproj = pytest.importorskip("pyproj")
    aqui = puente.transformador("EPSG:4326", sistema).transform(-3.7, 40.4)
    normal = pyproj.Transformer.from_crs("EPSG:4326", sistema, always_xy=True)
    assert aqui == pytest.approx(normal.transform(-3.7, 40.4), abs=1)
    vuelta = puente.transformador(sistema, "EPSG:4326").transform(*aqui)
    assert vuelta == pytest.approx((-3.7, 40.4))
