import pytest

from datos_publicos import Temas
from datos_publicos.temas.cliente import FUENTES


def test_info_y_ver(http_bde):
    temas = Temas(http_bde)
    assert temas.info()["tema"].tolist() == [
        "empleo", "hipotecas", "hogar", "poblacion", "precios", "salarios", "vivienda"]
    datos = temas.ver("Hipotecas ")
    euribor = datos.lista.index[datos.lista["id"] == "D_1NBAF472"][0]
    assert datos[euribor].id == "D_1NBAF472"
    with pytest.raises(ValueError, match="Hay: hipotecas, vivienda, hogar, empleo"):
        temas.ver("fútbol")


def test_la_lista_esta_bien_escrita():
    lista = Temas()._lista
    assert not lista.isna().any(axis=None)
    assert not lista.duplicated(["tema", "fuente", "id"]).any()
    for fuente, abre in zip(lista["fuente"], lista["abre"]):
        assert hasattr(FUENTES[fuente], abre)
