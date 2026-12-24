from types import SimpleNamespace

from datos_publicos import poner_fuente


def test_los_datos_llevan_su_fuente(ine, eurostat):
    assert set(ine.tabla(50913).datos()["fuente"]) == {"INE, tabla 50913"}
    assert set(ine.serie("IPC251856").datos()["fuente"]) == {"INE, serie IPC251856"}
    assert set(eurostat.tabla("une_rt_a").datos()["fuente"]) == {"Eurostat, tabla une_rt_a"}


def test_cita(ine):
    cita = ine.serie("IPC251856").cita()
    assert cita.startswith("Fuente: INE (www.ine.es), serie IPC251856.")
    assert "Consultado el" in cita


def test_la_cita_dice_cuando_se_actualizo(eurostat, seguridad_social):
    tabla = eurostat.tabla("une_rt_a")
    assert "Actualizado" not in tabla.cita()     # Eurostat lo dice al descargar
    tabla.datos()
    assert "Actualizado el 10/12/2026. Consultado el" in tabla.cita()
    tablas = seguridad_social.tablas().set_index("id")
    assert (f"Actualizado el {tablas['actualizada']['03fb']:%d/%m/%Y}."
            in seguridad_social.tabla("03fb").cita())


def test_nivel(ine, eurostat):
    assert ine.serie("IPC251856").nivel()["tiempo"] == "mensual"
    assert eurostat.tabla("une_rt_a").nivel() == {
        "territorio": "pais", "variable": "geo", "tiempo": "anual"}


class FiguraFalsa:
    """Lo justo de una figura de matplotlib, que no hace falta para instalar la librería."""
    texto = ""

    def get_figwidth(self):
        return 6

    def text(self, x, y, texto, **formato):
        self.texto = texto


def test_fuente_en_un_grafico(ine):
    grafico = SimpleNamespace(figure=FiguraFalsa())
    poner_fuente(grafico, ine.serie("IPC251856"), "Elaboración propia")
    lineas = grafico.figure.texto.splitlines()
    assert lineas[0].startswith("Fuente: INE") and lineas[-1] == "Elaboración propia"
    assert max(map(len, lineas)) <= 6 * 17
