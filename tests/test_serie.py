import pytest

from datos_publicos.ine.api import ErrorINE


def test_info(ine):
    info = ine.serie("IPC251856").info().set_index("dato")["valor"]
    assert info["frecuencia"] == "Mensual"
    assert info["Índices y Tasas"] == "Variación anual"


def test_datos(ine, http):
    df = ine.serie("IPC251856").datos(desde=2025, ultimos=4)
    assert df["serie_id"].unique().tolist() == ["IPC251856"]
    assert df["periodo"].iloc[-1] == "2025M12" and df["valor"].iloc[-1] == 2.9
    assert http.peticiones[-1][1]["date"] == "20250101:"


def test_serie_que_no_existe(ine):
    with pytest.raises(ErrorINE, match="NOEXISTE1"):
        ine.serie("NOEXISTE1").datos()


def test_identificadores_de_una_tabla(ine):
    assert ine.tabla(50913).series()["serie_id"].notna().all()
    with pytest.raises(ValueError, match="no da identificador"):
        ine.tabla(33387).series()
