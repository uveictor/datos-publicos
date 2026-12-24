import pandas as pd
import pytest

from datos_publicos import Agregador
from datos_publicos.banco_espana.serie import _leer_periodos, ordenar


def test_catalogo(bde):
    series = bde.series()
    assert series["id"].is_unique                            # una está en dos cuadros
    assert "DSPC102020CN20000_SS1.A" not in set(series["id"])    # anunciada, pero sin datos
    assert series["nombre"].str.startswith("Cotización y").any()    # venía mal escrita


@pytest.mark.parametrize("frase, id", [("euríbor a un año", "D_1NBAF472"),
                                       ("cambio del dólar", "DTCCBCEUSDEUR.B")])
def test_buscar(bde, frase, id):
    assert bde.buscar(frase)[1].id == id


def test_serie_mensual(bde):
    df = bde.serie("D_1NBAF472").datos(desde="2023-08", hasta="2023-09")
    assert df["valor"].tolist() == [1.0, 1.1]   # inventados: los de verdad son de EMMI
    assert df["periodo"].tolist() == ["2023M08", "2023M09"]
    assert df["fuente"].unique().tolist() == ["Banco de España, serie D_1NBAF472"]


def test_serie_diaria(bde):
    df = bde.serie("DTCCBCEUSDEUR.B").datos(hasta="1999-01-04")
    assert df[["periodo", "valor"]].to_numpy().tolist() == [["1999-01-04", 1.1789]]


def test_cuadro_que_en_la_web_se_llama_de_otra_manera(bde):
    df = bde.serie("D_TEY0R001").datos(ultimos=1)            # BE040C, en la web be04c
    assert df["periodo"].tolist() == ["2026T2"]


def test_la_encuesta_de_prestamos_nombra_las_series_por_su_alias(bde):
    assert bde.serie("PB_1_1.1").datos(ultimos=1)["valor"].tolist() == [20]


def test_una_serie_anunciada_sin_datos_en_la_web(bde):
    with pytest.raises(ValueError, match="anuncia la serie D_1NBAF472"):
        ordenar(pd.DataFrame(), bde.serie("D_1NBAF472").ficha)


def test_periodos():
    """El Banco los nombra por su último mes."""
    casos = {"trimestral": ("SEP 2026", "2026-07-01", "2026T3"),
             "semestral": ("DIC 2026", "2026-07-01", "2026S2"),
             "anual": ("2026", "2026-01-01", "2026"),
             "mensual": ("ENE 2026", "2026-01-01", "2026M01"),
             "diario": ("04 ENE 1999", "1999-01-04", "1999-01-04")}
    for frecuencia, (texto, fecha, periodo) in casos.items():
        assert _leer_periodos([texto], frecuencia) == ([pd.Timestamp(fecha)], [periodo])


def test_cuadro_entero(bde):
    cuadro = bde.abrir("tc_1_1")
    assert len(cuadro.info()) == 2
    assert cuadro.datos(ultimos=1)["serie_id"].nunique() == 2
    assert set(cuadro.datos("DTCCBCEUSDEUR.B")["serie_id"]) == {"DTCCBCEUSDEUR.B"}
    with pytest.raises(ValueError, match="no tiene esas series"):
        cuadro.datos("OTRA")


def test_varias_series(bde):
    series = bde.abrir(["D_1NBAF472", "DTCCBCEUSDEUR.B"])
    assert len(series.datos(ultimos=1)) == 2
    assert series.nivel()["tiempo"].tolist() == ["mensual", "diario"]


def test_cita_a_quien_elabora_el_dato(bde):
    cita = bde.serie("D_1NBAF472").cita()
    assert cita.startswith("Fuente: Banco de España (www.bde.es), serie D_1NBAF472.")
    assert "European Money Market Institute" in cita


def test_errores_y_guia(bde):
    with pytest.raises(ValueError, match="buscar"):
        bde.serie("NOEXISTE")
    with pytest.raises(ValueError, match="no tiene el cuadro"):
        bde.tabla("NOEXISTE")
    with pytest.raises(ValueError, match="no tiene datos en esas fechas"):
        bde.serie("D_1NBAF472").datos(desde=2050)
    assert all(len(texto) < 55 for texto in bde.info().to_numpy().ravel())


def test_en_un_dataset(bde):
    base = Agregador("pais", "anual")
    euribor = bde.serie("D_1NBAF472").datos()
    base.anadir("euribor", euribor, como="media", territorio="España")
    # 2023 empieza en agosto y a 2026 le falta diciembre: solo quedan los años enteros
    assert base.datos()["periodo"].tolist() == ["2024", "2025"]
