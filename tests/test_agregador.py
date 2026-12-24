import pandas as pd
import pytest

from datos_publicos import Agregador
from datos_publicos.comun.territorio import territorios


def datos(territorio, **valores):
    """datos("Galicia", **{"2024T1": 9.5}) se parece a lo que devuelve una tabla."""
    fechas = [pd.Period(p.replace("T", "Q").replace("M", "-")).start_time for p in valores]
    return pd.DataFrame({"fecha": fechas, "periodo": list(valores), "lugar": territorio,
                         "valor": list(valores.values()), "fuente": "INE, tabla 1"})


def test_junta_fuentes_que_nombran_distinto_el_territorio():
    eurostat = pd.DataFrame({"fecha": pd.Timestamp("2024-01-01"), "periodo": "2024",
                             "geo_codigo": ["ES61", "ES611"], "geo": ["Andalucía", "Almería"],
                             "valor": [8.6, 0.7], "fuente": "Eurostat, tabla x"})
    base = Agregador("comunidad", "anual")
    base.anadir("paro", datos("Andalucía", **{"2024": 15.0}))
    base.anadir("poblacion", eurostat)
    df = base.datos()
    assert df[["territorio_codigo", "paro", "poblacion"]].to_numpy().tolist() == [["01", 15.0, 8.6]]
    assert base.fuentes()["fuente"].tolist() == ["INE, tabla 1", "Eurostat, tabla x"]


def test_comunidad_y_provincia_no_se_confunden():
    provincia = pd.DataFrame({"Provincias": ["Madrid"], "Provincias_codigo": ["28"]})
    comunidad = pd.DataFrame({"CCAA": ["Madrid, Comunidad de"], "CCAA_codigo": ["13"]})
    assert territorios(provincia)["nivel"].tolist() == ["provincia"]
    assert territorios(comunidad)["nivel"].tolist() == ["comunidad"]


def test_un_anyo_a_medias_se_deja_vacio():
    trimestres = datos("Galicia", **{"2024T1": 1, "2024T2": 2, "2024T3": 3, "2024T4": 6,
                                     "2025T1": 9})
    base = Agregador("comunidad", "anual")
    base.anadir("media", trimestres, como="media").anadir("suma", trimestres, como="suma")
    assert base.datos()[["periodo", "media", "suma"]].to_numpy().tolist() == [["2024", 3, 12]]


def test_no_inventa_datos():
    base = Agregador("comunidad", "anual")
    trimestres = datos("Galicia", **{"2024T1": 1, "2024T2": 2, "2024T3": 3, "2024T4": 6})
    with pytest.raises(ValueError, match="como="):
        base.anadir("x", trimestres)
    with pytest.raises(ValueError, match="No se pueden repartir"):
        Agregador("comunidad", "mensual").anadir("x", trimestres)
    with pytest.raises(ValueError, match="estos datos son por comunidad"):
        Agregador("provincia").anadir("x", trimestres, como="media")


def test_dice_que_filtro_falta():
    df = pd.concat([datos("Galicia", **{"2023": 1, "2024": 2}).assign(Sexo=sexo)
                    for sexo in ("Hombres", "Mujeres")])
    with pytest.raises(ValueError, match="«Sexo» tiene Hombres, Mujeres"):
        Agregador("comunidad").anadir("x", df)


def test_siempre_pide_la_fuente(tmp_path):
    df = datos("Galicia", **{"2023": 1, "2024": 2}).drop(columns="fuente")
    base = Agregador("comunidad")
    with pytest.raises(ValueError, match="Falta la fuente"):
        base.anadir("x", df)
    base.anadir("x", df, fuente="Fuente: elaboración propia")
    base.guardar(tmp_path / "base.xlsx")
    fuentes = pd.read_excel(tmp_path / "base.xlsx", sheet_name="fuentes")
    assert fuentes["fuente"].tolist() == ["elaboración propia"]


def test_un_grupo_de_paises_no_es_una_provincia():
    geo = ["ES", "EA21", "EFTA", "EEA31", "DE_TOT", "ES61"]
    niveles = territorios(pd.DataFrame({"geo_codigo": geo, "geo": geo}))["nivel"]
    assert niveles.tolist() == ["pais"] * 5 + ["comunidad"]
