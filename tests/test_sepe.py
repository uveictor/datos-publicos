import pytest

from datos_publicos.comun.http import ClienteHTTP, Incompleto

TOTAL = {"Sexo": "Total", "Edad": "Total", "Sector": "Total"}


def test_buscar_y_abrir(sepe):
    assert sepe.buscar("desempleo por municipios")[1].id == "paro"
    assert sepe.buscar("contratos temporales")[1].id == "contratos"
    with pytest.raises(ValueError, match="Hay: paro, contratos"):
        sepe.tabla("afiliados")


def test_paro(sepe):
    tabla = sepe.tabla("paro")
    assert tabla.nivel() == {"territorio": "municipio", "variable": "Municipio",
                             "tiempo": "mensual"}
    df = tabla.datos({"Municipio": "Abla", **TOTAL})
    assert df["periodo"].tolist() == ["2026M01", "2026M11"]      # sin fechas, el último año
    assert df["valor"].tolist() == [65, 61]
    assert set(df["Municipio_codigo"]) == {"04001"} and set(df["Provincia_codigo"]) == {"04"}
    assert set(df["fuente"]) == {"SEPE, tabla paro"}
    # Hombres y mujeres por edad, y los sectores, suman lo mismo que el total
    madrid = tabla.datos({"Municipio": "28079"}, ultimos=1)
    total = madrid.loc[madrid[list(TOTAL)].eq("Total").all(axis=1), "valor"].iloc[0]
    assert madrid.loc[madrid["Edad"] != "Total", "valor"].sum() == total
    assert madrid.loc[madrid["Sector"] != "Total", "valor"].sum() == total


def test_cifras_ocultas(sepe):
    df = sepe.tabla("paro").datos({"Municipio": "Abla", "Sector": "Industria"}, desde="2026-01",
                                  hasta="2026-01")
    assert df["valor"].isna().all() and df["secreto"].all()


def test_varios_anyos(sepe):
    """En 2016 los códigos venían sin el cero de delante."""
    df = sepe.tabla("paro").datos({"Municipio": "Abla", **TOTAL}, hasta="2016", ultimos=1)
    assert df[["periodo", "valor"]].values.tolist() == [["2016M12", 83]]


def test_municipios_con_el_mismo_nombre(sepe):
    tabla = sepe.tabla("paro")
    with pytest.raises(ValueError, match="16135.*35013"):
        tabla.datos({"Municipio": "Moya"})
    assert set(tabla.datos({"Municipio": "35013"})["Provincia"]) == {"Palmas, Las"}


def test_contratos(sepe):
    df = sepe.tabla("contratos").datos({"Municipio": "28079"})
    total = df["Sexo"].eq("Total") & df["Sector"].eq("Total")
    assert df.loc[df["Sexo"] != "Total", "valor"].sum() == df.loc[total, "valor"].iloc[0]


def test_un_trozo_no_vale(tmp_path):
    http = ClienteHTTP(tmp_path)
    respuesta = type("Respuesta", (), {"status_code": 206, "content": b"a;b",
                                       "raise_for_status": lambda self: None})()
    http.sesion = type("Sesion", (), {"get": lambda self, url, timeout: respuesta})()
    with pytest.raises(Incompleto, match="un trozo"):
        http.get_bytes("https://ejemplo.es/paro.csv")
    assert not list(tmp_path.iterdir())
