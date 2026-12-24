import pandas as pd
import pytest

from datos_publicos.comun.territorio import territorios


def datos(columna, codigos, valores):
    return pd.DataFrame({columna: codigos, f"{columna}_codigo": codigos, "valor": valores,
                         "unidad": "Euros", "fuente": "INE, tabla 1"})


def test_cada_isla_en_su_provincia(mapas):
    espana = mapas.mapa("provincia").datos()
    assert espana["codigo"].tolist() == ["07", "28", "35"]
    assert espana["nombre"].tolist() == ["Balears, Illes", "Madrid", "Palmas, Las"]
    europa = mapas.mapa("provincia", europa=True).datos()
    assert {"ES531", "FR101", "28"} <= set(europa["codigo"])    # con Eurostat, isla a isla


def test_municipios_por_paginas_y_por_provincia(mapas, http_mapas):
    municipios = mapas.mapa("municipio", provincia="Madrid").datos()
    assert municipios["codigo"].tolist() == ["28079", "28092"]
    assert http_mapas.peticiones[-1][1]["where"] == "cpro IN ('28')"


def test_secciones_y_distritos(mapas, http_mapas):
    mapa = mapas.mapa("seccion", municipio="Madrid", anyo=2025)
    assert mapa.info()["codigo"].tolist() == ["2807901001", "2807901002"]
    url, parametros = http_mapas.peticiones[-1]
    assert "s2025" in url and parametros["filter"] == "CUMUN IN ('28079')"
    distritos = mapas.mapa("distrito", provincia="28")           # el último año
    assert distritos.datos()["codigo"].tolist() == ["2807901"]
    assert distritos.id == "secciones 2026"


def test_los_errores_ayudan(mapas):
    for opciones, mensaje in [(("barrio",), "No hay mapa"), (("seccion",), "36.000"),
                              (("municipio", "Madriz"), "Madrid"),
                              (("seccion", "28", None, False, 1990), "Hay de: 2025, 2026")]:
        with pytest.raises(ValueError, match=mensaje):
            mapas.mapa(*opciones)


def test_situar(mapas):
    puntos = pd.DataFrame({"latitud": [40.5, 40.5, 10], "longitud": [0.5, 1.5, 0]})
    assert mapas.situar(puntos)["territorio"].tolist()[:2] == ["Madrid", "Móstoles"]
    assert mapas.situar(puntos)["territorio"].isna().tolist() == [False, False, True]
    puntos["longitud"] = 1.0         # justo en el límite de los dos: no se repite la fila
    assert len(mapas.situar(puntos)) == 3


def test_pintar(mapas):
    grafico = mapas.pintar(datos("Municipios", ["28079", "28092"], [10, 30]), titulo="Renta")
    colores = grafico.figure.axes[1]
    assert colores.get_ylabel() == "Euros"
    assert colores.get_ylim() == (10, 30)
    pie = grafico.figure.texts[0].get_text()
    assert "Fuente: INE, tabla 1." in pie and "Mapa: INE" in pie


def test_pintar_avisa(mapas):
    with pytest.warns(UserWarning, match="28999"):
        mapas.pintar(datos("Municipios", ["28079", "28999"], [10, 30]))
    with pytest.raises(ValueError, match="varios datos"):
        mapas.pintar(datos("Municipios", ["28079", "28079"], [10, 30]))
    with pytest.raises(ValueError, match="Falta la fuente"):
        mapas.pintar(datos("Municipios", ["28079"], [10]).drop(columns="fuente"))


def test_pintar_europa_y_canarias(mapas):
    paises = pd.DataFrame({"geo_codigo": ["ES", "FR", "EU27_2020"],
                           "geo": ["Spain", "France", "EU"],
                           "valor": [-1, 2, 1], "fuente": "Eurostat, tabla x"})
    mapas.pintar(paises)
    provincias = datos("Provincias", ["Madrid", "Palmas, Las"], [1, 2])
    grafico = mapas.pintar(provincias)
    assert len(grafico.patches) == 1       # el recuadro de Canarias


def test_municipios_distritos_y_secciones_juntos():
    """Las tablas de renta del INE los traen mezclados."""
    df = datos("Unidades territoriales", ["28079", "2807901", "2807901001"], [1, 2, 3])
    assert territorios(df)["nivel"].tolist() == ["municipio", "distrito", "seccion"]
