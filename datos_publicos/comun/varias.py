"""Varias tablas, series o encuestas que se piden juntas. Sirve para cualquier fuente."""
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .filtros import es_lista


class Varias:
    """Se usa como una sola. En la primera columna está de dónde sale cada fila."""

    def __init__(self, partes, columna):
        """partes: {nombre: tabla, serie o encuesta}
        columna: cómo se llama la columna que las distingue, "tabla" o "periodo"
        """
        self.partes = partes
        self.columna = columna

    def __repr__(self):
        return "\n".join(repr(parte) for parte in self.partes.values())

    def __getitem__(self, nombre):
        return self.partes[str(nombre)]

    def __iter__(self):
        return iter(self.partes.values())

    def info(self, variable=None):
        """Como en una sola: las variables de cada una, o los valores de una variable."""
        return self._juntar(lambda parte: parte.info(variable) if variable else parte.info())

    def datos(self, *filtros, **opciones):
        """Admite lo mismo que datos() en una sola, y se aplica a todas."""
        return self._juntar(lambda parte: parte.datos(*filtros, **opciones))

    def origen(self):
        """Una ficha por cada una, para citar los datos."""
        return [parte.origen() for parte in self]

    def cita(self):
        return "\n".join(parte.cita() for parte in self)

    def nivel(self):
        """El detalle de cada una. Para compararlas hay que usar el menor de todos."""
        return pd.DataFrame([{self.columna: nombre, **parte.nivel()}
                             for nombre, parte in self.partes.items()])

    def _juntar(self, pedir):
        def con_nombre(nombre):
            try:
                df = pedir(self.partes[nombre])
            except ValueError as error:
                raise ValueError(f"En {self.partes[nombre]}: {error}") from None
            if self.columna not in df.columns:
                df.insert(0, self.columna, nombre)
            return df

        # De pocas en pocas, para no saturar al servidor
        with ThreadPoolExecutor(4) as hilos:
            return pd.concat(hilos.map(con_nombre, self.partes), ignore_index=True)


def una_o_varias(ids, abrir, columna):
    """Si llega un solo identificador se abre tal cual. Si llega una lista, van juntas."""
    if not es_lista(ids):
        return abrir(ids)
    if not len(ids):
        raise ValueError("La lista está vacía.")
    return Varias({str(id): abrir(id) for id in ids}, columna)
