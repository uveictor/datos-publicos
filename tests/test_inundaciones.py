import pandas as pd
import pytest


def test_poblacion_suma_las_zonas_de_cada_municipio(inundaciones):
    df = inundaciones.poblacion(100)
    # 03063 había perdido el cero, y Zaldibar tiene mal el código
    assert dict(zip(df["municipio_codigo"], df["valor"])) == {"03063": 7, "28079": 15, "48095": 4}
    assert df["fuente"].unique().tolist() == ["MITECO, mapa agua:Zif_riesgo_pob_q100"]


def test_situar_da_el_mayor_riesgo(inundaciones, http_inundaciones):
    puntos = pd.DataFrame({"latitud": [40.5], "longitud": [0.7]})
    assert inundaciones.situar(puntos)["periodo_inundacion"].tolist() == [100]
    assert len(http_inundaciones.peticiones) == 3       # 10, 50 y 100: no sigue con 500
    assert "POINT%280.7+40.5%29" in http_inundaciones.peticiones[0][0]


def test_las_zonas_se_cortan_por_el_municipio(inundaciones):
    pytest.importorskip("geopandas")
    mapa = inundaciones.zonas("Madrid", 100)
    zonas = mapa.datos()
    assert zonas.total_bounds.tolist() == [0.5, 40, 1, 41]     # la zona llegaba hasta 1,5
    assert zonas["fuente"].tolist() == ["MITECO, mapa agua:Zi_laminas_q100"]
    assert "Ministerio para la Transición Ecológica" in mapa.cita()
    assert inundaciones.zonas("Madrid", 10).datos().empty


def test_pintar(inundaciones):
    pytest.importorskip("geopandas")
    grafico = inundaciones.pintar("Madrid")
    leyenda = [texto.get_text() for texto in grafico.get_legend().get_texts()]
    assert leyenda == ["10 años", "100 años", "500 años"]
    pie = grafico.figure.texts[0].get_text()
    assert "q10, " in pie and "q500" in pie and "Mapa: INE" in pie
    assert grafico.get_title() == "Madrid: zonas inundables por ríos"


def test_los_errores_dicen_que_hay(inundaciones):
    with pytest.raises(ValueError, match="Hay de: 100, 500"):
        inundaciones.zonas("Cádiz", 10, origen="mar")
    with pytest.raises(ValueError, match="rio, mar"):
        inundaciones.poblacion(100, origen="lluvia")
