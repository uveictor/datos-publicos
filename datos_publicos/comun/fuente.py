"""Para que los datos vayan siempre acompañados de su fuente."""
import textwrap


class ConFuente:
    """Lo heredan las tablas, series y encuestas. Cada una dice su origen()."""

    siglas = ""   # "INE", para la columna 'fuente' de los datos

    def _con_fuente(self, df):
        """Añade a cada fila de dónde sale: "INE, tabla 2852"."""
        origen = self.origen()
        return df.assign(fuente=f"{self.siglas}, {origen['tipo']} {origen['id']}")

    def cita(self):
        """La fuente en una línea, para ponerla debajo de un gráfico o de una tabla."""
        origen = self.origen()
        nombre = f" {origen['nombre'].rstrip('.')}." if origen["nombre"] else ""
        # Varias licencias piden decir cuándo actualizó los datos la fuente, si ella lo dice
        actualizado = (f" Actualizado el {_dia(origen['actualizado'])}."
                       if origen.get("actualizado") else "")
        return (f"Fuente: {origen['fuente']}, {origen['tipo']} {origen['id']}.{nombre}"
                f"{actualizado} Consultado el {_dia(origen['consultado'])}.")

    def enlace(self):
        """La página en la que se puede ver."""
        return self.origen()["url"]

    def publicado(self, filas):
        """Vuelve a pedir unas filas de datos() por otro camino, para comprobarlas.

        Devuelve, con el mismo índice, 'publicado', 'margen' (lo que redondea la fuente) y
        'ver_en' (dónde verlo). Las filas que la fuente no tiene no salen.
        """
        raise NotImplementedError


def _dia(fecha):
    """'2026-12-24' -> '24/12/2026'"""
    return "/".join(reversed(fecha.split("-")))


def poner_fuente(grafico, *de):
    """Escribe la fuente debajo de un gráfico de pandas o de matplotlib.

    ax = df.plot()
    poner_fuente(ax, tabla)      # admite varias: poner_fuente(ax, tabla, serie)

    Para guardarlo sin que se corte: ax.figure.savefig("grafico.png", bbox_inches="tight")
    """
    citas = [dato if isinstance(dato, str) else dato.cita() for dato in de]
    # Las largas se parten, para que no sean más anchas que el gráfico
    letras = int(grafico.figure.get_figwidth() * 17)
    citas = [textwrap.fill(cita, letras) for cita in citas]
    grafico.figure.text(0, -0.02, "\n".join(citas), fontsize=8, color="dimgray", va="top")
    return grafico


def unidad_de(df):
    """«Personas», «Personas, en miles» o, en Eurostat, la columna 'unit'."""
    if "unidad" not in df.columns:
        return ", ".join(df["unit"].unique()) if "unit" in df.columns else ""
    escala = df["escala"] if "escala" in df.columns else ""
    textos = (df["unidad"] + ", en " + escala).str.replace(", en $", "", regex=True)
    return "; ".join(textos.unique())
