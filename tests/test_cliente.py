import pytest

from datos_publicos.comun.varias import Varias
from datos_publicos.ine.serie import Serie
from datos_publicos.ine.tabla import Tabla


@pytest.mark.parametrize("frase, operacion", [
    ("paro juvenil por provincias desde 2015", "EPA"),
    ("cuánto gastan las familias en comida", "EPF"),
    ("inflasion", "IPC"),          # con errata
    ("sueldo de las mujeres", "EAES"),
    ("bodas", "MNPM"),
])
def test_buscar_entiende_palabras_corrientes(ine, frase, operacion):
    assert f'ine.tablas("{operacion}")' in list(ine.buscar(frase).lista["abrir"])


def test_un_resultado_se_abre_por_su_numero(ine):
    resultados = ine.buscar("paro por provincias")
    assert "paro" in resultados[1].nombre.lower()
    with pytest.raises(IndexError, match="desde 1"):
        resultados[0]


def test_buscar_sin_resultados(ine):
    resultados = ine.buscar("xyzxyz")
    assert len(resultados) == 0
    assert "Sin resultados" in repr(resultados)


def test_catalogo_completo(ine):
    operaciones = ine.operaciones()
    assert len(operaciones) > 200
    assert operaciones.query("codigo == 'EPF'")["microdatos"].iloc[0]


def test_tablas_de_una_operacion(ine):
    tablas = ine.tablas("epf", contiene="comunidad")
    assert len(tablas) > 0
    assert tablas["nombre"].str.contains("comunidad", case=False).all()


def test_operacion_sin_tablas_dice_donde_mirar(ine):
    with pytest.raises(ValueError, match="Búscalas en https"):
        ine.tablas("Estadística del taxi")
    with pytest.raises(ValueError, match="No conozco"):
        ine.tablas("ZZZ")


def test_api_directa(ine):
    assert ine.api("VARIABLES_OPERACION", "IPC")[0]["Nombre"] == "Tipo de dato"


def test_info_dice_que_usar(ine):
    assert {"buscar", "abrir", "tabla", "serie", "encuesta"} <= set(ine.info()["usa"])
    # pandas corta en pantalla los textos de 50 letras o más
    assert all(len(texto) < 50 for texto in ine.info().to_numpy().ravel())
    assert list(ine.info("EPF")["hay"]) == ["tablas", "series", "microdatos", "web"]


@pytest.mark.parametrize("que, tipo", [
    (50913, Tabla),
    ("t20/e245/p08/l0/01001.px", Tabla),
    ("https://www.ine.es/jaxiT3/Tabla.htm?t=50913&L=0", Tabla),
    ("https://www.ine.es/jaxi/Tabla.htm?path=/t20/e245/p08/l0/&file=01001.px", Tabla),
    ("IPC251856", Serie),
    (["IPC251856", "IPC290750"], Varias),
])
def test_abrir_reconoce_lo_que_es(ine, que, tipo):
    assert isinstance(ine.abrir(que), tipo)


def test_abrir_dice_que_hacer_si_no_lo_reconoce(ine):
    with pytest.raises(ValueError, match="ine.buscar"):
        ine.abrir("paro")
    with pytest.raises(ValueError, match="por otro las series"):
        ine.abrir([2852, "IPC251856"])


def test_variables_y_valores(ine):
    assert "Tipo de dato" in list(ine.variables("IPC")["nombre"])
    assert ine.valores("total nacional", "IPC")["id"].tolist() == [16473]


def test_series_por_sus_variables(ine, http):
    series = ine.series("IPC", {"Total Nacional": "Total Nacional",
                                "Tipo de dato": "Variación anual"})
    assert "IPC290750" in list(series["serie_id"])
    # «Variación anual» está dos veces en el INE: se piden las dos
    assert http.peticiones[-1][1] == {"det": 2, "g1": ["349:16473"], "g2": ["3:74", "3:86"]}
    with pytest.raises(ValueError, match="No existe la variable"):
        ine.series("IPC", {"Color": "Rojo"})
    with pytest.raises(ValueError, match="Hace falta algún filtro"):
        ine.series("IPC", {})


def test_varias_a_la_vez(ine):
    uno = ine.serie("IPC251856").datos()
    dos = ine.serie(["IPC251856", "IPC251856"]).datos()
    assert dos.equals(uno)      # repetida, solo se pide una vez
    juntas = ine.tabla([50913, 33387])
    assert set(juntas.info()["tabla"]) == {"50913", "33387"}
    with pytest.raises(ValueError, match="En .*No existe la variable"):
        juntas.info("Color")
