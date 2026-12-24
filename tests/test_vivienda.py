import pytest

from datos_publicos import Agregador, auditar
from datos_publicos.comun.territorio import territorios


def test_buscar_y_abrir(vivienda):
    assert vivienda.buscar("alquiler por municipios")[1].id == "VDP001"
    assert vivienda.buscar("obra nueva")[1].id == "VDP005"
    assert vivienda.abrir("vdp006").id == "VDP006"
    with pytest.raises(ValueError, match="no tiene la tabla «VDP099». Hay: VDP006"):
        vivienda.tabla("VDP099")


def test_todas_las_tablas(vivienda):
    for id in vivienda.tablas()["id"]:
        tabla = vivienda.tabla(id)
        df = tabla.datos()
        variables = ["fecha", *tabla.variables]
        assert not df.duplicated(variables).any(), id
        assert {"periodo", "valor", "unidad", "fuente"} <= set(df.columns), id
        assert tabla.nivel()["territorio"] in ("provincia", "municipio"), id


def test_valor_tasado(vivienda):
    tabla = vivienda.tabla("VDP006")
    df = tabla.datos({"Provincia": "Madrid"}, desde="2026")
    assert df["valor"].tolist() == [4047.5, 4089.6]
    assert df["periodo"].tolist() == ["2026T1", "2026T2"]
    assert str(df["fecha"].iloc[1].date()) == "2026-04-01"
    assert df["Provincia_codigo"].tolist() == ["28", "28"]
    # España viene dos veces en el fichero, y Ceuta no tenía dato en 1995
    assert tabla.datos({"Nivel": "Nacional"}, ultimos=1)["valor"].tolist() == [2355]
    assert tabla.datos({"Provincia": "51"}, hasta=1995)["valor"].isna().all()


def test_niveles(vivienda):
    df = vivienda.tabla("VDP006").datos(ultimos=1)
    niveles = territorios(df).assign(Nivel=df["Nivel"]).drop_duplicates()
    assert set(zip(niveles["Nivel"], niveles["nivel"], niveles["codigo"])) == {
        ("Nacional", "pais", "ES"), ("Comunidad", "comunidad", "13"),
        ("Comunidad", "comunidad", "18"), ("Provincia", "provincia", "28"),
        ("Provincia", "provincia", "51")}


def test_alquiler(vivienda):
    tabla = vivienda.tabla("VDP001")
    df = tabla.datos({"Municipio": "Madrid", "Dato": "Alquiler mensual", "Medida": "Mediana",
                      "Tipo de vivienda": "Colectiva"})
    assert df["valor"].tolist() == [825, 868.8]
    assert set(df["unidad"]) == {"Euros al mes"}
    assert set(tabla.datos({"Municipio": "09027"})["Dato"]) == {"Viviendas alquiladas"}


def test_compraventas(vivienda):
    df = vivienda.tabla("VDP003").datos({"Antigüedad": "Nueva"})
    cifras = df.set_index(["Nivel", "Régimen", "Dato"])["valor"]
    assert cifras["Provincia", "Libre", "Compraventas"] == 1384
    assert cifras["Provincia", "Libre", "Precio medio"] == 462697.1
    # Los ceros del fichero que no son ceros
    assert cifras.isna()["Provincia", "Protegida", "Precio medio"]
    assert cifras.isna()["Nacional", "Libre", "Compraventas"]


def test_huecos(vivienda):
    suelo = vivienda.tabla("VDP004").datos({"Tamaño del municipio": "Mayor 50000 hab"})
    assert suelo["valor"].count() == 1                      # «n.s.» y «.»
    obra = vivienda.tabla("VDP005").datos({"Provincia": "Palmas, Las", "Estado": "Terminada",
                                           "Régimen": "Protegida"})
    assert len(obra) == 2 and obra["valor"].isna().all()    # vacío


def test_filtros_que_no_existen(vivienda):
    tabla = vivienda.tabla("VDP006")
    with pytest.raises(ValueError, match="no tiene el valor «Madriz».*Madrid"):
        tabla.datos({"Provincia": "Madriz"})
    with pytest.raises(ValueError, match="No hay datos"):
        tabla.datos(desde=2030)


def test_varias_y_en_un_dataset(vivienda):
    varias = vivienda.tabla(["VDP006", "VDP002"]).datos({"Nivel": "Provincia"}, ultimos=1)
    assert set(varias["tabla"]) == {"VDP006", "VDP002"}
    base = Agregador(territorio="provincia", periodo="trimestral")
    base.anadir("precio", vivienda.tabla("VDP006").datos({"Nivel": "Provincia"}, desde=2026))
    df = base.datos()
    assert df.loc[df["territorio"] == "Madrid", "precio"].tolist() == [4047.5, 4089.6]


def test_sin_segunda_via(vivienda):
    auditoria = auditar(vivienda.tabla("VDP006").datos(ultimos=1))
    assert set(auditoria.datos()["resultado"]) == {"sin comprobar"}
