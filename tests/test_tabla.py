import pandas as pd
import pytest

from datos_publicos.ine.api import ErrorINE


def test_info_muestra_variables_y_valores(ine):
    tabla = ine.tabla(50913)
    assert "Tipo de dato" in list(tabla.info()["variable"])
    assert "Variación anual" in list(tabla.info("tipo de dato")["nombre"])


def test_filtros_por_nombre_codigo_e_id(ine, http):
    comunidad, grupo = "Comunidades y Ciudades Autónomas", "Tipo de dato"
    ine.tabla(50913).datos({comunidad: ["Nacional", "07"], grupo: 74}, ultimos=2)
    _, parametros = http.peticiones[-1]
    assert parametros["tv"] == ["349:16473", "70:9003", "3:74"]
    assert parametros["nult"] == 2


def test_fechas_se_piden_completas(ine, http):
    ine.tabla(50913).datos(desde="2025", hasta="2025-12")
    assert http.peticiones[-1][1]["date"] == "20250101:20251231"


def test_nacional_y_comunidades_van_en_la_misma_columna(ine):
    df = ine.tabla(50913).datos()
    assert set(df["Comunidades y Ciudades Autónomas"]) == {"Nacional", "Castilla y León"}
    assert set(df["Comunidades y Ciudades Autónomas_codigo"]) == {"00", "07"}


def test_tabla_mensual(ine):
    dato = ine.tabla(50913).datos().iloc[0]
    assert dato["periodo"] == "2025M12"
    assert dato["fecha"] == pd.Timestamp("2025-12-01")
    assert dato["estado"] == "Definitivo"
    assert dato["valor"] == 2.9


def test_tabla_de_texto_separa_el_avance(ine):
    df = ine.tabla(33387).datos()
    assert list(df["periodo"].unique()) == ["2025", "2024"]
    assert df.loc[0, "estado"] == "Avance"


def test_tabla_antigua_px(ine, http):
    df = ine.tabla("t20/e245/p08/l0/01001.px").datos({"Sexo": "Mujeres"}, desde=2022)
    assert http.peticiones[-1][1]["tv"] == ["sexo:mujeres"]
    assert set(df["periodo"]) == {"2022"}


def test_tabla_sin_fechas(ine):
    tabla = ine.tabla(68617)
    assert tabla.datos()["fecha"].isna().all()
    with pytest.raises(ValueError, match="no indica fechas"):
        tabla.datos(desde=2020)


def test_los_errores_ayudan(ine):
    tabla = ine.tabla(50913)
    with pytest.raises(ValueError, match="Opciones: Comunidades"):
        tabla.info("Provincias")
    with pytest.raises(ValueError, match="Castilla y León"):
        tabla.datos({"Comunidades y Ciudades Autónomas": "Castila y Leon"})
    with pytest.raises(ErrorINE, match="no tiene la tabla"):
        ine.tabla(99999999).datos()
    with pytest.raises(ErrorINE, match="pide menos datos"):
        ine.tabla(30824).datos()


def test_nombre_repetido_no_se_elige_solo(ine):
    tabla = ine.tabla(50913)
    valores = tabla.variables["Tipo de dato"]
    tabla.variables["Tipo de dato"] = pd.concat(
        [valores, pd.DataFrame([{"id": 86, "nombre": "Variación anual",
                                 "codigo": "9", "filtro": "3:86"}])])
    with pytest.raises(ValueError, match="74.*86"):
        tabla.datos({"Tipo de dato": "Variación anual"})
