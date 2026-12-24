import pandas as pd
import pytest

from datos_publicos import Agregador, auditar

FECHAS = {"T1": "01-01", "T2": "04-01", "T3": "07-01", "T4": "10-01"}
PARO = {"Madrid": ("28", [8.0, 9.0, 10.0, 11.0]), "Sevilla": ("41", [18.0, 19.0, 20.0, 21.0])}


class HTTPDosVias:
    """Un INE con la tabla 1 (dos provincias y cuatro trimestres) y sus series, S28 y S41."""

    def get_json(self, url, params=None, refrescar=False):
        if "GRUPOS_TABLA/1" in url:
            return [{"Id": 5, "Nombre": "Provincias"}]
        if "VALORES_GRUPOSTABLA" in url:
            return [{"Id": int(codigo), "Nombre": nombre, "Codigo": codigo, "FK_Variable": 115}
                    for nombre, (codigo, _) in PARO.items()]
        assert refrescar, "La comprobación no puede usar la copia guardada"
        nombre = next(n for n, (codigo, _) in PARO.items() if url.endswith(f"S{codigo}"))
        return {"MetaData": [{"Nombre": nombre}],
                "Data": [{"Fecha": f"2025-{dia}T00:00:00.000+01:00", "Valor": valor}
                         for dia, valor in zip(FECHAS.values(), PARO[nombre][1])]}


@pytest.fixture
def http():
    return HTTPDosVias()


@pytest.fixture
def paro():
    return pd.DataFrame([
        {"fecha": pd.Timestamp(f"2025-{dia}"), "periodo": f"2025{trimestre}", "Provincias": nombre,
         "Provincias_codigo": codigo, "valor": valores[n], "unidad": "Tasas",
         "serie_id": f"S{codigo}", "fuente": "INE, tabla 1"}
        for nombre, (codigo, valores) in PARO.items()
        for n, (trimestre, dia) in enumerate(FECHAS.items())])


def test_todo_coincide_tambien_desde_un_csv(paro, http, tmp_path):
    assert auditar(paro, http=http).datos()["resultado"].unique() == ["coincide"]
    paro.to_csv(tmp_path / "paro.csv", index=False)
    guardado = pd.read_csv(tmp_path / "paro.csv")
    assert auditar(guardado, http=http).datos()["resultado"].unique() == ["coincide"]


def test_descubre_una_cifra_y_un_nombre_cambiados(paro, http):
    paro.loc[0, "valor"] = 8.1
    paro.loc[1, "Provincias"] = "Sevilla"      # el número es el de Madrid
    auditoria = auditar(paro, http=http)
    assert auditoria.datos()["resultado"].tolist()[:3] == ["distinto", "no encontrado", "coincide"]
    assert auditoria.datos().loc[1, "publicado"] == 8.0
    assert "6 coincide" in repr(auditoria)


def test_dataset_repite_el_calculo(paro, http):
    base = Agregador("provincia", "anual").anadir("paro", paro, como="media")
    auditoria = auditar(base, http=http)
    assert auditoria.datos()["publicado"].tolist() == [9.5, 19.5]
    camino = auditoria.camino(1)
    assert camino["paso"].tolist().count("publicado") == 4
    assert camino.iloc[-3:]["detalle"].tolist() == ["media de 4 datos", "9.5", "coincide"]


def test_lo_que_no_se_puede_comprobar_se_dice(http, tmp_path):
    gasto = pd.DataFrame({"territorio": ["Madrid"], "periodo": [2025], "valor": [30.0]})
    base = Agregador("provincia").anadir("gasto", gasto, fuente="INE, microdatos EPF 2025")
    auditoria = auditar(base, http=http)
    assert auditoria.datos()["resultado"].tolist() == ["sin comprobar"]
    assert "a mano" in repr(auditoria)
    assert "publicado" not in auditoria.camino(1)["paso"].tolist()
    auditoria.guardar(tmp_path / "auditoria.xlsx")
    hojas = pd.read_excel(tmp_path / "auditoria.xlsx", sheet_name=None)
    assert list(hojas) == ["resumen", "datos", "origen", "fuentes"]


def test_maximo_y_columnas_que_faltan(paro, http):
    auditoria = auditar(paro, maximo=2, http=http)
    assert len(auditoria.datos()) == 2 and "2 de 8" in repr(auditoria)
    with pytest.raises(ValueError, match="fuente"):
        auditar(paro.drop(columns="fuente"), http=http)
