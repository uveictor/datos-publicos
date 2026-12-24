"""Cada cuánto se publica un dato, y a qué periodo pertenece."""
import re

import pandas as pd

# De más a menos detalle, con los días que tiene como mínimo cada periodo
DIAS = {"diario": 1, "semanal": 7, "mensual": 28, "trimestral": 90, "semestral": 181,
        "anual": 365}
# '2026M08' y '2026-08' son meses. '2026T3' y '2026-Q3', trimestres.
FORMAS = {"diario": r"\d{4}-\d\d-\d\d$", "semanal": r"\d{4}-W\d+$",
          "mensual": r"\d{4}(M|-)\d\d$", "trimestral": r"\d{4}-?[TQ]\d$",
          "semestral": r"\d{4}-?S\d$", "anual": r"\d{4}$"}


def frecuencia(df):
    """'mensual', 'anual'... según cómo están escritos los periodos o, si no, las fechas."""
    periodos = df["periodo"].dropna().astype(str).unique()
    for nombre, forma in FORMAS.items():
        if len(periodos) and all(re.match(forma, periodo) for periodo in periodos):
            return nombre
    fechas = pd.Series(df["fecha"].dropna().unique()).sort_values()
    if len(fechas) < 2:
        return ""
    separacion = fechas.diff().dt.days.median()
    return next(n for n in reversed(DIAS) if separacion >= DIAS[n])
