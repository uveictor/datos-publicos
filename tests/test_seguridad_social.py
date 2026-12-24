import pandas as pd
import pytest

from datos_publicos.comun.territorio import nivel_mas_pequeno, territorios
from datos_publicos.seguridad_social import tabla as modulo
from datos_publicos.seguridad_social.tabla import leer_mes, separar

TOTAL = {"Sexo": "Total Sexo", "Regímenes": "TODOS LOS REGÍMENES"}


def test_tablas_y_buscar(seguridad_social):
    tablas = seguridad_social.tablas()
    assert tablas["id"].tolist() == ["04mb09", "14m25", "17m", "1ud", "03fb",
                                     "rg0425", "rg05", "hogar06", "reta04b"]
    assert tablas["grupo"].iloc[4] == "Afiliados Fin de mes"
    assert tablas["nombre"].iloc[4] == "Por sexo, CC.AA y regimen (Ultimo dia)"
    assert seguridad_social.buscar("despidos")[1].id == "17m"
    assert seguridad_social.buscar("autónomos")[1].id == "04mb09"
    assert seguridad_social.buscar("salarios por provincia")[1].id == "rg05"
    with pytest.raises(ValueError, match="no tiene la tabla «99»"):
        seguridad_social.tabla("99")


def test_datos(seguridad_social):
    tabla = seguridad_social.tabla("03FB")
    assert tabla.nivel() == {"territorio": "comunidad", "variable": "comunidades autónomas",
                             "tiempo": "mensual"}
    df = tabla.datos()
    assert len(df) == 2 * 6 * 2 * 3
    assert df["periodo"].unique().tolist() == ["2026M10", "2026M11"]
    assert set(df["fuente"]) == {"Seguridad Social, tabla 03fb"}
    total = df[(df[list(TOTAL)] == list(TOTAL.values())).all(axis=1)]
    nacional = total[total["comunidades autónomas"] == "Total Nacional"]
    assert nacional["valor"].tolist() == [22_598_276, 22_583_799]
    lugares = territorios(total)
    assert lugares["codigo"].tolist() == ["ES", "01", "04", "13", "18", "19"] * 2
    # Los hombres y las mujeres suman el total de cada fila, salvo quien no lo dice
    madrid = df[(df["comunidades autónomas_codigo"] == "13") & (df["periodo"] == "2026M11")
                & (df["Regímenes"] == TOTAL["Regímenes"])].set_index("Sexo")["valor"]
    assert madrid["Total Sexo"] == pytest.approx(madrid["Mujer"] + madrid["Varón"], abs=20)


def test_lo_que_se_pide_a_la_web(seguridad_social, pxweb):
    seguridad_social.tabla("03fb").datos(
        {"comunidades autónomas": ["Madrid, Comunidad de", "01"], **TOTAL}, ultimos=1)
    enviado = pxweb.enviado[-1]
    assert [v for campo, v in enviado.items() if campo.endswith("ValuesListBox")] == [
        [1], [1, 3], [0], [0]]
    assert enviado["__VIEWSTATE"] == "abc/123"   # sin esto, la web no contesta


def test_las_tablas_grandes_van_por_partes(seguridad_social, pxweb, monkeypatch):
    monkeypatch.setattr(modulo, "MAXIMO", 40)    # un mes son 36 cifras
    seguridad_social.tabla("03fb").datos()
    # Los dos primeros envíos son los índices
    meses = [next(v for campo, v in envio.items() if campo.endswith("ctl01$VariableValueSelect$"
                  "VariableValueSelect$ValuesListBox")) for envio in pxweb.enviado[2:]]
    assert meses == [[0], [1]]


def test_fechas_y_provisionales(seguridad_social):
    tabla = seguridad_social.tabla("17m")
    df = tabla.datos({"Causas de bajas": "Total", "Tipo contrato": "Total"})
    assert set(df["estado"]) == {"Provisional"}
    assert "51" in set(df["Causas de bajas_codigo"])
    with pytest.raises(ValueError, match="esas fechas"):
        tabla.datos(desde=2030)
    assert {leer_mes(mes).strftime("%Y-%m-%d") for mes in
            ["202611", "20261130", "Noviembre 2026", "Noviembre 2026 (p)"]} == {"2026-11-01"}


def test_de_una_tabla_repetida_vale_la_ultima(seguridad_social):
    """La de actividades está dos veces en la web, y la vieja se quedó en marzo."""
    assert "CNAE 25- 2digitos" in seguridad_social.tabla("rg0425").nombre


def test_bases(seguridad_social):
    tabla = seguridad_social.tabla("rg05")
    assert tabla.nivel()["territorio"] == "provincia"
    df = tabla.datos()
    unidades = df.groupby("Tipo_registro")["unidad"].unique().str[0].to_dict()
    assert unidades == {"Bases medias": "Euros al mes", "Cotizantes": "Cotizantes"}
    nacional = df[(df["Provincia"] == "Total Nacional") & (df["periodo"] == "2026M06")
                  & (df["Sexo"] == "Total por sexo")].set_index("Tipo_registro")["valor"]
    assert nacional["Cotizantes"] == 17_981_369
    assert nacional["Bases medias"] == pytest.approx(2349.20, abs=0.01)


def test_sin_cotizantes_no_hay_base(seguridad_social):
    df = seguridad_social.tabla("hogar06").datos()
    claves = ["Sexo", "Nacionalidad", "Tramo_base", "Tipo_contrato"]
    ancho = df.pivot(index=claves, columns="Valores", values="valor")
    vacias = ancho["COTIZANTES UNICOS"] == 0
    assert vacias.any() and (ancho["BASE MEDIA"].isna() == vacias).all()


def test_grupos_de_cotizacion_enteros():
    """El cuarto junta varios grupos, y no se le puede poner un solo código."""
    grupos = ["Total (RG)", "1. Ingenieros", "2. Peritos", "3. Jefes", "4 - 7. Ayudantes",
              "8 - 11. Oficiales"]
    assert separar(grupos)["nombre"].tolist() == grupos


def test_provincias_escritas_a_su_manera():
    provincias = pd.DataFrame({"Provincia": ["TOTAL PROVINCIA", "A CORUÑA", "ALACANT - ALICANTE",
                                             "CASTELLO", "SANTA CRUZ TENERIFE", "VALENCIA"]})
    assert territorios(provincias)["codigo"].tolist() == ["ES", "15", "03", "12", "38", "46"]


def test_edades_no_son_codigos():
    edades = ["TOTAL", "16 o menos años", "17", "18", "19", "70 o más años"]
    assert separar(edades)["nombre"].tolist() == edades


def test_granada_tambien_es_un_pais():
    paises = separar(["TOTAL", "724. España", "4. Afganistán", "308. Granada", "250. Francia"])
    assert paises["codigo"].tolist() == ["", "724", "004", "308", "250"]
    assert nivel_mas_pequeno({"País": paises}) == ("", "")
