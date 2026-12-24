import pandas as pd
import pytest

from datos_publicos import media_ponderada

HOGARES = pd.DataFrame({"zona": ["A", "A", "A", "B"], "gasto": [10, 20, 30, 50],
                        "peso": [1, 1, 2, 5]})


def test_media_y_error():
    r = media_ponderada(HOGARES[HOGARES["zona"] == "A"], "gasto", "peso").iloc[0]
    assert r["media"] == 22.5 and r["muestra"] == 3 and r["representa"] == 4
    # (1·12,5)² + (1·2,5)² + (2·7,5)² = 387,5; entre 4², por 3/2 y con raíz
    error = (387.5 / 16 * 3 / 2) ** 0.5
    assert r["cv"] == pytest.approx(100 * error / 22.5)
    assert r["hasta"] - r["desde"] == pytest.approx(2 * 1.96 * error)


def test_con_pesos_iguales_es_el_error_de_siempre():
    df = HOGARES.assign(peso=7)
    r = media_ponderada(df, "gasto", "peso").iloc[0]
    assert r["cv"] == pytest.approx(100 * df["gasto"].sem() / df["gasto"].mean())


def test_por_grupos_y_con_huecos():
    df = pd.concat([HOGARES, pd.DataFrame({"zona": ["A"], "gasto": [None], "peso": [9]})])
    r = media_ponderada(df, "gasto", "peso", por="zona").set_index("zona")
    assert r["media"].tolist() == [22.5, 50]
    assert pd.isna(r.loc["B", "cv"])          # con una sola fila no hay error que calcular
    assert df.columns.tolist() == ["zona", "gasto", "peso"]
