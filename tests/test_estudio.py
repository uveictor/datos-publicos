import pandas as pd
import pytest

from datos_publicos import Agregador, Estudio, estudio


@pytest.fixture
def paro():
    return pd.DataFrame({
        "fecha": pd.to_datetime(["2025-01-01", "2025-04-01"]), "periodo": ["2025T1", "2025T2"],
        "Provincias_codigo": ["01", "28"], "geo": ["NA", "ES"], "estado": ["Definitivo", None],
        "escala": ["", ""], "valor": [0.1 + 0.2, None], "secreto": [False, True],
        "fuente": "INE, tabla 1"})


def test_vuelven_iguales_en_otra_sesion(paro, tmp_path):
    Estudio(tmp_path / "e").guardar("paro", paro)
    guardado = Estudio(tmp_path / "e")
    pd.testing.assert_frame_equal(guardado.datos("paro"), paro)
    assert guardado.info().loc[0, ["nombre", "filas", "fuente"]].tolist() == [
        "paro", 2, "INE, tabla 1"]


def test_no_se_pisan_sin_querer(paro, tmp_path):
    e = Estudio(tmp_path)
    e.guardar("paro", paro)
    e.guardar("paro", paro)                   # con los mismos datos no pasa nada
    revisado = paro.assign(valor=[0.4, None])
    with pytest.raises(ValueError, match="cambiar=True"):
        e.guardar("paro", revisado)
    assert e.datos("paro")["valor"][0] == paro["valor"][0]
    e.guardar("paro", revisado, cambiar=True)
    assert e.datos("paro")["valor"][0] == 0.4


def test_avisa_si_se_toca_el_fichero(paro, tmp_path):
    e = Estudio(tmp_path)
    e.guardar("paro", paro)
    fichero = tmp_path / "paro.csv"
    fichero.write_bytes(fichero.read_bytes().replace(b"\n", b"\r\n"))
    pd.testing.assert_frame_equal(e.datos("paro"), paro)
    fichero.write_text(fichero.read_text().replace("Definitivo", "Provisional"))
    with pytest.raises(ValueError, match="se ha modificado"):
        e.datos("paro")


def test_revisar_cuenta_lo_que_ha_cambiado(paro, tmp_path, monkeypatch):
    e = Estudio(tmp_path)
    e.guardar("paro", paro)
    e.guardar("mio", pd.DataFrame({"gasto": [1, 2, 3]}), fuente="Fuente: INE, EPF 2025")
    assert e.info()["fuente"].tolist() == ["INE, tabla 1", "INE, EPF 2025"]

    class Auditada:
        def datos(self):
            return pd.DataFrame({"resultado": ["coincide", "distinto"]})

    monkeypatch.setattr(estudio, "auditar", lambda df, maximo: Auditada())
    revision = e.revisar().set_index("nombre").drop(columns="guardado")
    assert revision.loc["paro"].tolist() == [1, 1, 0, 0]
    assert revision.loc["mio"].tolist() == [0, 0, 0, 3]


def test_lo_que_no_se_puede_guardar(paro, tmp_path):
    e = Estudio(tmp_path)
    with pytest.raises(ValueError, match="fuente"):
        e.guardar("paro", paro.drop(columns="fuente"))
    with pytest.raises(ValueError, match="Agregador"):
        e.guardar("base", Agregador())
    with pytest.raises(ValueError, match="barras"):
        e.guardar("../paro", paro)
    with pytest.raises(ValueError, match="nada guardado"):
        e.datos("ipc")
