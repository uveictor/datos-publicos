"""Medias de los microdatos: cada fila cuenta por los hogares o personas que representa."""


def media_ponderada(df, valor, peso, por=None):
    """La media de una variable, con el margen de error de la muestra.

    df: lo que devuelve datos() de una encuesta
    valor: la variable, "GASTO". Para un porcentaje, una columna con 100 y 0
    peso: el factor, "FACTOR" en la EPF y "FACTOREL" en la EPA
    por: para una media por grupo, "CCAA" o ["CCAA", "SEXO"]

    Salen la media, su coeficiente de variación (cv, en porcentaje), el intervalo de confianza
    del 95 % (de 'desde' a 'hasta'), las filas de la muestra y a cuántos representan.

    El error es aproximado y suele quedarse corto: cuenta con los pesos, pero no con que las
    encuestas eligen barrios y no hogares sueltos, que no viene en los microdatos. En la EPF de
    2025 sale entre un 5 y un 33 % menor que el del INE, según la comunidad. Si el INE publica
    el suyo (tabla 74003 para la EPF), usa ese.
    """
    por = [por] if isinstance(por, str) else list(por or [])
    datos = df[por].assign(valor=df[valor].astype(float), peso=df[peso]).dropna()
    grupos = datos.groupby(por, observed=True) if por else datos.groupby(lambda _: 0)

    datos["suma"] = datos["valor"] * datos["peso"]
    pesos = grupos["peso"].transform("sum")
    media = grupos["suma"].transform("sum") / pesos
    # Lo que aporta cada fila al error de una media ponderada (linealización de Taylor)
    datos["error"] = (datos["peso"] * (datos["valor"] - media) / pesos) ** 2

    resultado = grupos.agg(media=("suma", "sum"), error=("error", "sum"),
                           muestra=("peso", "size"), representa=("peso", "sum"))
    resultado["media"] /= resultado["representa"]
    n = resultado["muestra"]
    error = (resultado.pop("error") * n / (n - 1).where(n > 1)) ** 0.5
    resultado.insert(1, "cv", 100 * error / resultado["media"].abs())
    resultado.insert(2, "desde", resultado["media"] - 1.96 * error)
    resultado.insert(3, "hasta", resultado["media"] + 1.96 * error)
    return resultado.reset_index(drop=not por)
