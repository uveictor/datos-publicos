import pandas as pd
import pytest

from datos_publicos.eurostat.tabla import _fechas


@pytest.mark.parametrize("frase", ["paro por edad y sexo", "unemployment by age"])
def test_buscar_en_espanol_y_en_ingles(eurostat, frase):
    assert 'eurostat.tabla("une_rt_a")' in list(eurostat.buscar(frase).lista["abrir"])


def test_el_tema_es_la_carpeta(eurostat):
    tablas = eurostat.tablas().set_index("id")
    assert tablas.loc["une_rt_a", "tema"] == "Unemployment - LFS adjusted series"


def test_info(eurostat):
    tabla = eurostat.tabla("une_rt_a")
    assert list(tabla.info()["variable"]) == ["freq", "age", "unit", "sex", "geo"]
    assert list(tabla.info("geo")["nombre"]) == ["Spain", "France"]


def test_filtros_por_nombre_y_codigo(eurostat, http_eurostat):
    eurostat.tabla("une_rt_a").datos({"geo": ["Spain", "FR"], "sex": "Total"}, desde=2020)
    assert http_eurostat.parametros["geo"] == ["ES", "FR"]
    assert http_eurostat.parametros["sex"] == ["T"]
    with pytest.raises(ValueError, match="Algunas opciones"):
        eurostat.tabla("une_rt_a").datos({"geo": "Espagne"})


def test_cada_valor_en_su_sitio(eurostat):
    df = eurostat.tabla("une_rt_a").datos().set_index(["geo_codigo", "sex_codigo"])
    assert df.loc[("ES", "T"), "valor"] == 10.5
    assert df.loc[("FR", "T"), "valor"] == 7.7


def test_fechas():
    fechas = _fechas(["2025", "2025-S2", "2025-Q3", "2025-08", "2026-W01", "2025-03-04"])
    assert list(fechas) == [pd.Timestamp(f) for f in (
        "2025-01-01", "2025-07-01", "2025-07-01", "2025-08-01", "2025-12-29", "2025-03-04")]


def test_temas_y_guia(eurostat):
    assert "Unemployment - LFS adjusted series" in list(eurostat.temas("unemployment")["tema"])
    assert "une_rt_a" in list(eurostat.tablas(tema="lfs adjusted series")["id"])
    assert {"buscar", "tablas", "abrir"} <= set(eurostat.info()["usa"])
    assert all(len(texto) < 55 for texto in eurostat.info().to_numpy().ravel())


def test_abrir(eurostat):
    direccion = "https://ec.europa.eu/eurostat/databrowser/view/une_rt_a/default/table?lang=en"
    assert eurostat.abrir(direccion).id == eurostat.abrir("une_rt_a").id
    with pytest.raises(ValueError, match="no tiene la tabla"):
        eurostat.abrir("xyz")


def test_nivel(eurostat, http_eurostat):
    tabla = eurostat.tabla("une_rt_a")
    tabla.datos(nivel="nuts2")
    assert http_eurostat.parametros["geoLevel"] == "nuts2"
    with pytest.raises(ValueError):
        tabla.datos({"geo": "Spain"}, nivel="nuts2")
    with pytest.raises(ValueError):
        tabla.datos(nivel="barrio")
