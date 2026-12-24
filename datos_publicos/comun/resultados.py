"""Lo que devuelve buscar() en cualquier fuente."""
import pandas as pd


class Resultados:
    """Lista numerada de lo encontrado. r[1] abre el primer resultado."""

    def __init__(self, filas, columnas, abrir, ayuda):
        """filas: una tupla por resultado, con las columnas dadas
        abrir: una función por resultado, que se llama al hacer r[numero]
        ayuda: qué decir si no hay resultados
        """
        self.lista = pd.DataFrame(filas, columns=columnas)
        self.lista.index += 1
        self._abrir = abrir
        self._ayuda = ayuda

    def __getitem__(self, numero):
        if numero not in self.lista.index:
            raise IndexError(f"Hay {len(self)} resultados, numerados desde 1.")
        return self._abrir[numero - 1]()

    def __len__(self):
        return len(self.lista)

    def __repr__(self):
        if self.lista.empty:
            return f"Sin resultados. {self._ayuda}"
        return self.lista.to_string(max_colwidth=70)

    def _repr_html_(self):
        """Así lo muestra un notebook."""
        return repr(self) if self.lista.empty else self.lista.to_html()
