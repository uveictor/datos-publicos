import pytest


@pytest.fixture
def hogares(ine):
    return ine.encuesta("EPF", 2025, "hogar")


def test_elige_el_fichero(ine, hogares):
    assert hogares.fichero == "EPFhogar"       # y no EPFmhogar
    with pytest.raises(ValueError, match="EPFhogar, EPFmhogar"):
        ine.encuesta("EPF", 2025)


def test_info(hogares):
    assert list(hogares.info()["variable"]) == ["NUMERO", "CCAA", "FACTOR"]
    assert hogares.info("ccaa")["nombre"].tolist() == ["Andalucía", "Madrid"]
    with pytest.raises(ValueError, match="no tiene códigos"):
        hogares.info("FACTOR")
    with pytest.raises(ValueError, match="No existe"):
        hogares.info("RENTA")


def test_datos_conserva_los_ceros_de_los_codigos(hogares):
    df = hogares.datos()
    assert df["CCAA"].tolist() == ["01", "13", "99"]
    assert df["FACTOR"].sum() == 13.5
    assert df["FACTOR"].isna().sum() == 1


def test_etiquetas_y_columnas(hogares):
    df = hogares.datos(columnas=["factor", "ccaa"], etiquetas=True)
    assert list(df.columns) == ["FACTOR", "CCAA"]
    assert df["CCAA"].tolist() == ["Andalucía", "Madrid", "99"]


def test_catalogo_de_encuestas(ine):
    assert {"EPF", "EPA", "ECV"} <= set(ine.encuestas()["operacion"])
    assert "2016" in set(ine.encuestas("EPF")["periodo"])
    with pytest.raises(ValueError, match="No hay microdatos de EPF de 1970"):
        ine.encuesta("EPF", 1970)


def test_el_buscador_encuentra_microdatos(ine):
    assert 'ine.encuestas("EPF")' in list(ine.buscar("presupuestos familiares").lista["abrir"])


def test_varios_anos_juntos(ine):
    df = ine.encuesta("EPF", range(2024, 2026), "hogar").datos(["CCAA"])
    assert list(df.columns) == ["periodo", "CCAA"]
    assert df["periodo"].tolist() == ["2024"] * 3 + ["2025"] * 3
