"""Peticiones reales: pytest -m real

Si fallan estas y no las demás, es que alguna fuente ha cambiado algo.
"""
import pandas as pd
import pytest

from datos_publicos import (
    INE,
    SEPE,
    Agregador,
    BancoEspana,
    Eurostat,
    Inundaciones,
    Mapas,
    MinisterioVivienda,
    SeguridadSocial,
    Temas,
    auditar,
    media_ponderada,
)
from datos_publicos.comun.http import ClienteHTTP

pytestmark = pytest.mark.real


@pytest.fixture
def ine(tmp_path):
    return INE(ClienteHTTP(tmp_path))   # sin copia local


def test_tabla_con_grupos(ine):
    df = ine.tabla(2852).datos({"Provincias": "Madrid", "Sexo": "Total"}, desde=2021, hasta=2021)
    assert df["valor"].tolist() == [6751251]
    assert df["Provincias_codigo"].tolist() == ["28"]


def test_tabla_de_texto(ine):
    df = ine.tabla(33387).datos({"tipo de material": "1.  Biomasa"}, ultimos=2)
    assert len(df) == 2 and df["valor"].gt(0).all()


def test_tabla_antigua(ine):
    df = ine.tabla("t20/e245/p08/l0/01001.px").datos({"Sexo": "Mujeres"}, ultimos=1)
    assert len(df) == 16


def test_serie(ine):
    df = ine.serie("IPC251856").datos(desde="2025-12", hasta="2025-12")
    assert df["valor"].tolist() == [2.9]


def test_microdatos_cuadran_con_la_tabla_publicada(ine):
    hogares = ine.encuesta("EPF", 2025, "hogar").datos(["GASTOT", "FACTOR"])
    publicado = ine.tabla(73990).datos(
        {"Comunidad autónoma de residencia": "Total Nacional", "Tipo de dato": "Dato base",
         "Gastos medios, distribución e índice": "Gasto medio por hogar"}, desde=2025, hasta=2025)
    calculado = hogares["GASTOT"].sum() / hogares["FACTOR"].sum()
    assert round(calculado, 2) == publicado["valor"].iloc[0]


def test_medias_por_comunidad_cuadran_con_el_ine(ine):
    encuesta = ine.encuesta("EPF", 2025, "hogar")
    hogares = encuesta.datos(["CCAA", "GASTOT", "FACTOR"], etiquetas=True)
    hogares["gasto"] = hogares["GASTOT"] / hogares["FACTOR"]
    calculado = media_ponderada(hogares, "gasto", "FACTOR", por="CCAA").assign(periodo=2025)
    base = Agregador("comunidad")
    base.anadir("calculado", calculado, valor="media", fuente=encuesta.cita())
    base.anadir("publicado", ine.tabla(73990).datos(
        {"Tipo de dato": "Dato base",
         "Gastos medios, distribución e índice": "Gasto medio por hogar"}, desde=2025, hasta=2025))
    df = base.datos()
    assert len(df) == 19
    assert (df["calculado"] - df["publicado"]).abs().max() < 0.006


def test_microdatos_antiguos_cuadran_con_lo_publicado(ine):
    hogares = ine.encuesta("EPF", [2006, 2015], "hogar").datos(["GASTOT", "FACTOR"])
    sumas = hogares.groupby("periodo")[["GASTOT", "FACTOR"]].sum()
    # La 10628 es la tabla de entonces. Las actuales corrigen esos años un 0,2 %
    publicado = ine.tabla(10628).datos(
        {"Subgrupos de gasto (3 dígitos)": "Total", "Tipo de dato": "Dato base",
         "Gastos totales, medios y distribución porcentual": "Gasto medio por hogar"},
    ).set_index("periodo")["valor"]
    for periodo, gasto in (sumas["GASTOT"] / sumas["FACTOR"]).items():
        assert gasto == pytest.approx(publicado[periodo], abs=0.01)


def test_nacimientos_de_1980(ine):
    assert len(ine.encuesta("MNPN", 1980, "datos nacimientos").datos()) == 571_018


def test_series_por_variables(ine):
    series = ine.series("IPC", {"Total Nacional": "Total Nacional",
                                "Grupos ECOICOP": "Índice general",
                                "Tipo de dato": "Variación anual"})
    df = ine.serie(series["serie_id"]).datos(ultimos=1)
    assert set(df["serie_id"]) == set(series["serie_id"])


def test_eurostat(tmp_path):
    tabla = Eurostat(ClienteHTTP(tmp_path)).tabla("une_rt_a")
    df = tabla.datos({"geo": "Spain", "sex": "T", "age": "Y15-74", "unit": "PC_ACT"},
                     desde=2020, hasta=2022)
    assert df["periodo"].tolist() == ["2020", "2021", "2022"]
    assert df["valor"].between(5, 30).all()


def test_banco_de_espana(tmp_path):
    bde = BancoEspana(ClienteHTTP(tmp_path))
    assert len(bde.series()) > 12_000
    # El primer cambio oficial del euro
    df = bde.serie("DTCCBCEUSDEUR.B").datos(hasta="1999-01-04")
    assert df["valor"].tolist() == [1.1789]
    assert bde.buscar("euríbor a un año")[1].datos(desde="2023-08-01")["valor"].max() > 4


def test_dataset_por_comunidades(tmp_path, ine):
    paro = ine.tabla(65334).datos({"Sexo": "Ambos sexos", "Edad": "Total"}, desde=2024)
    poblacion = Eurostat(ClienteHTTP(tmp_path)).tabla("demo_r_d2jan").datos(
        {"sex": "Total", "age": "Total"}, desde=2024, nivel="nuts2")
    base = Agregador("comunidad", "anual")
    base.anadir("paro", paro, como="media").anadir("poblacion", poblacion)
    df = base.datos()
    assert len(df[df["periodo"] == "2024"].dropna()) == 19   # con Ceuta y Melilla


def test_mapas(tmp_path):
    pytest.importorskip("geopandas")
    mapas = Mapas(ClienteHTTP(tmp_path))
    assert len(mapas.mapa("comunidad").datos()) == 19
    assert len(mapas.mapa("provincia").datos()) == 52
    sol = pd.DataFrame({"latitud": [40.4169], "longitud": [-3.7035]})
    assert mapas.situar(sol, provincia="Madrid")["territorio"].tolist() == ["Madrid"]
    seccion = mapas.situar(sol, nivel="seccion", municipio="Madrid", anyo=2025)
    assert seccion["territorio_codigo"].str.startswith("2807901").all()   # el distrito Centro


def test_renta_por_secciones_cabe_en_el_mapa(tmp_path, ine):
    """La renta de 2024 usa las secciones de 2025."""
    pytest.importorskip("geopandas")
    renta = ine.tabla(31097).datos({"Indicadores de renta media y mediana":
                                    "Renta neta media por hogar"}, desde=2024, hasta=2024)
    codigos = set(renta["Unidades territoriales_codigo"])
    mapa = Mapas(ClienteHTTP(tmp_path)).mapa("seccion", municipio="Móstoles", anyo=2025)
    assert set(mapa.datos()["codigo"]) <= codigos


def test_inundaciones(tmp_path):
    pytest.importorskip("geopandas")
    inundaciones = Inundaciones(ClienteHTTP(tmp_path))
    paiporta = inundaciones.zonas("Paiporta", 100).datos()
    assert 0.1 < paiporta.to_crs(25830).area.sum() / 1e6 < 0.3       # km2
    puntos = pd.DataFrame({"latitud": [39.4283, 40.4169], "longitud": [-0.4177, -3.7035]})
    situados = inundaciones.situar(puntos)["periodo_inundacion"]     # Paiporta y la Puerta del Sol
    assert situados.isna().tolist() == [False, True]
    poblacion = inundaciones.poblacion(500).set_index("municipio_codigo")["valor"]
    assert len(poblacion) > 2000 and poblacion["30030"] > 100_000     # Murcia


def test_ministerio_de_vivienda(tmp_path):
    """El precio más alto de la burbuja: 2.101,4 euros por metro cuadrado."""
    precios = MinisterioVivienda(ClienteHTTP(tmp_path)).tabla("VDP006")
    df = precios.datos({"Nivel": "Nacional"}, desde=2008, hasta="2008-03")
    assert df["valor"].tolist() == [2101.4]


def test_sepe(tmp_path):
    """La suma de los municipios es el paro de España: en 2016 aún se daban todas las cifras."""
    df = SEPE(ClienteHTTP(tmp_path)).tabla("paro").datos(
        {"Sexo": "Total", "Edad": "Total", "Sector": "Total"}, desde="2016-12", hasta="2016-12")
    assert df["valor"].sum() == 3_702_974


def test_seguridad_social(tmp_path):
    """Los afiliados de diciembre de 2016, que también publica el Banco de España."""
    http = ClienteHTTP(tmp_path)
    df = SeguridadSocial(http).tabla("03f").datos(
        {"Sexo": "Total Sexo", "Regímenes": "TODOS LOS REGÍMENES"}, desde="2016-12",
        hasta="2016-12")
    nacional = df["Provincia"] == "Total Nacional"
    assert df.loc[nacional, "valor"].tolist() == [17_741_897]
    assert df.loc[~nacional, "valor"].sum() == 17_741_897
    banco = BancoEspana(http).serie("DEPSEGS1AF_XRTODS.M").datos(desde="2016-12", hasta="2016-12")
    assert banco["valor"].tolist() == [17_741_897]


def test_bases_de_cotizacion(tmp_path):
    """La media de las provincias, según sus cotizantes, es la de España."""
    df = SeguridadSocial(ClienteHTTP(tmp_path)).tabla("rg05").datos(
        {"Sexo": "Total por sexo"}, desde="2024-12", hasta="2024-12")
    bases = df.pivot(index="Provincia", columns="Tipo_registro", values="valor")
    nacional = bases.loc["Total Nacional"]
    provincias = bases.drop("Total Nacional")
    assert provincias["Cotizantes"].sum() == nacional["Cotizantes"]
    media = (provincias["Bases medias"] * provincias["Cotizantes"]).sum() / nacional["Cotizantes"]
    assert media == pytest.approx(nacional["Bases medias"], abs=0.01)


@pytest.mark.parametrize("tema", ["hipotecas", "vivienda", "hogar", "empleo", "precios",
                                  "salarios", "poblacion"])
def test_todo_lo_de_un_tema_se_abre(tmp_path, tema):
    datos = Temas(ClienteHTTP(tmp_path)).ver(tema)
    for numero, abre in datos.lista["abre"].items():
        abierto = datos[numero]
        assert len(abierto.info() if abre in ("tabla", "serie") else abierto)


def test_auditoria(tmp_path, ine):
    """Las dos vías de cada fuente tienen que dar lo mismo."""
    http = ClienteHTTP(tmp_path)
    eurostat, bde = Eurostat(http), BancoEspana(http)
    for df in [ine.tabla(65334).datos({"Edad": "Total"}, ultimos=1),
               ine.tabla(33387).datos(ultimos=2),                          # de texto
               ine.tabla("t20/e245/p08/l0/01001.px").datos(ultimos=1),
               ine.serie("IPC290750").datos(ultimos=12),
               eurostat.tabla("une_rt_a").datos({"age": "Y15-74"}, ultimos=1),
               bde.serie("D_1NBAF472").datos(), bde.tabla("TI_1_7").datos(ultimos=2)]:
        assert auditar(df, http=http).datos()["resultado"].unique().tolist() == ["coincide"]
