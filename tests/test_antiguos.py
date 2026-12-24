"""Los microdatos en formatos antiguos, con un diseño y unos ficheros inventados."""
import pandas as pd
import pytest
from conftest import hacer_zip

from datos_publicos.ine import antiguos

VARIABLES = pd.DataFrame(
    [("prueba", "CCAA", "1", "2", "0", "A", "Comunidad autónoma"),
     ("prueba", "GASTO", "3", "5", "2", "N", "Gasto anual"),
     ("prueba", "FACTOR", "8", "4", "0", "N", "Factor de elevación")],
    columns=["diseno", "variable", "inicio", "largo", "decimales", "tipo", "descripcion"])
CODIGOS = pd.DataFrame([("prueba", "CCAA", "13", "Madrid")],
                       columns=["diseno", "variable", "codigo", "nombre"])


@pytest.fixture
def abrir(monkeypatch, http):
    catalogo = {"antiguos_variables": VARIABLES, "antiguos_codigos": CODIGOS}
    monkeypatch.setattr(antiguos, "leer_catalogo", catalogo.get)

    def abrir(zip, miembro="hogares.txt", separador="", largo=""):
        http.sesion.zip = zip
        ficha = pd.Series({"url": "https://www.ine.es/prueba.zip", "miembro": miembro,
                           "diseno": "prueba", "separador": separador, "largo": largo},
                          name="hogares")
        return antiguos.EncuestaAntigua("Prueba", "1990", ficha, http)
    return abrir


def test_posiciones_fijas(abrir):
    # La segunda línea acaba antes, y la tercera ya trae escrita la coma
    encuesta = abrir(hacer_zip({"hogares.txt": "13012501000\r\n0100050\r\n13 12,5  20\r\n"}))
    df = encuesta.datos(etiquetas=True)
    assert df["CCAA"].tolist() == ["Madrid", "01", "Madrid"]
    assert df["GASTO"].tolist() == [12.5, 0.5, 12.5]
    assert df["FACTOR"].sum() == 1020 and df["FACTOR"].isna().sum() == 1
    assert encuesta.info()["variable"].tolist() == ["CCAA", "GASTO", "FACTOR"]
    assert list(encuesta.datos(["factor"]).columns) == ["FACTOR"]


def test_con_separador(abrir):
    encuesta = abrir(hacer_zip({"hogares.txt": "CCAA;GASTO;FACTOR\n01;12,5;3\n13;.;4\n"}),
                     separador=";")
    df = encuesta.datos()
    assert df["CCAA"].tolist() == ["01", "13"]
    assert df["GASTO"].sum() == 12.5 and df["FACTOR"].sum() == 7


def test_un_zip_dentro_de_otro(abrir):
    zip = hacer_zip({"1990.zip": hacer_zip({"datos.zip": hacer_zip({"h.txt": "13012501000\n"})})})
    assert abrir(zip, "1990.zip>datos.zip>h.txt").datos()["GASTO"].tolist() == [12.5]


def test_varios_tipos_de_linea(abrir):
    zip = hacer_zip({"hogares.txt": "13012501000\n13OTRA\n"})
    assert len(abrir(zip, largo="11").datos()) == 1


def test_el_catalogo_llega_a_los_anos_setenta(ine):
    encuestas = ine.encuestas().set_index("operacion")
    assert encuestas["desde"].min() <= "1975"
    assert {"1980-1981", "2006", "2015", "2016", "2025"} <= set(ine.encuestas("EPF")["periodo"])
    ficheros, variables, codigos = map(
        antiguos.leer_catalogo, ("antiguos", "antiguos_variables", "antiguos_codigos"))
    assert set(ficheros["diseno"]) == set(variables["diseno"]) >= set(codigos["diseno"])
    assert not variables.duplicated(["diseno", "variable"]).any()
    assert not codigos.duplicated(["diseno", "variable", "codigo"]).any()
