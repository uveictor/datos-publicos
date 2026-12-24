"""Guarda los datos de un estudio como estaban el día que se usaron."""
import hashlib
import json
from datetime import date
from pathlib import Path

import pandas as pd

from .auditoria import auditar

RESULTADOS = ["coincide", "distinto", "no encontrado", "sin comprobar"]


class Estudio:
    """Una carpeta con un CSV por cada tabla de datos, y un índice con su fecha y su fuente.

    estudio = Estudio("paro_2026")
    estudio.guardar("paro", tabla.datos(desde=2010))   # una sola vez
    estudio.datos("paro")                              # los mismos, aunque pasen años
    estudio.info()                                     # qué hay guardado
    estudio.revisar()                                  # qué ha cambiado la fuente desde entonces
    """

    def __init__(self, carpeta):
        self.carpeta = Path(carpeta)
        self._ruta_indice = self.carpeta / "indice.json"
        self._indice = {}
        if self._ruta_indice.exists():
            self._indice = json.loads(self._ruta_indice.read_text(encoding="utf-8"))

    def __repr__(self):
        return f"Estudio en {self.carpeta}: {', '.join(self._indice) or 'vacío'}"

    def info(self):
        """Qué hay guardado, desde cuándo y de dónde sale."""
        columnas = ["guardado", "filas", "fuente"]
        return pd.DataFrame([{"nombre": nombre, **{c: ficha[c] for c in columnas}}
                             for nombre, ficha in self._indice.items()],
                            columns=["nombre", *columnas])

    def guardar(self, nombre, df, fuente=None, cambiar=False):
        """Guarda unos datos con la fecha de hoy, y los devuelve.

        nombre: cómo se va a llamar el fichero
        df: lo que devuelve datos(), o un DataFrame tuyo
        fuente: de dónde sale, si el DataFrame no trae la columna 'fuente'
        cambiar: para sustituir los que ya haya con ese nombre
        """
        if not isinstance(df, pd.DataFrame):
            raise ValueError("Guarda lo que devuelve datos(). Si es un Agregador, guarda cada "
                             "dato antes de añadirlo, y así se podrá auditar.")
        if Path(nombre).name != nombre:
            raise ValueError("El nombre no puede llevar barras.")
        if fuente is None:
            if "fuente" not in df.columns:
                raise ValueError("Falta la fuente: escríbela en 'fuente', o usa cita() de la "
                                 "encuesta de la que salen los datos.")
            fuente = "; ".join(df["fuente"].unique())
        fuente = fuente.removeprefix("Fuente: ")

        df = df.reset_index(drop=True)
        texto = df.to_csv(index=False, lineterminator="\n")
        huella = hashlib.sha256(texto.encode()).hexdigest()
        if nombre in self._indice and not cambiar:
            ficha = self._indice[nombre]
            if ficha["huella"] != huella:
                raise ValueError(
                    f"«{nombre}» ya está guardado desde el {ficha['guardado']}, con otros datos. "
                    f"Para usar aquellos, datos(\"{nombre}\"). Para sustituirlos por estos, "
                    "cambiar=True.")
            return self.datos(nombre)

        self.carpeta.mkdir(parents=True, exist_ok=True)
        self._fichero(nombre).write_bytes(texto.encode())
        # Un CSV no distingue el código "01" del número 1, ni un texto vacío de un hueco
        self._indice[nombre] = {
            "guardado": date.today().isoformat(), "filas": len(df), "fuente": fuente,
            "huella": huella, "tipos": {c: _tipo(df[c]) for c in df.columns},
            "con_huecos": [c for c in df.columns if df[c].isna().any()]}
        self._ruta_indice.write_text(json.dumps(self._indice, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
        return self.datos(nombre)

    def datos(self, nombre):
        """Los datos guardados, iguales que el primer día."""
        if nombre not in self._indice:
            raise ValueError(f"No hay nada guardado como «{nombre}». "
                             f"Hay: {', '.join(self._indice) or 'nada todavía'}.")
        ficha = self._indice[nombre]
        # Git, en Windows, cambia los finales de línea
        contenido = self._fichero(nombre).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(contenido).hexdigest() != ficha["huella"]:
            raise ValueError(f"{self._fichero(nombre)} se ha modificado después de guardarlo. "
                             "Recupera el original, o vuelve a guardarlo con cambiar=True.")
        tipos = ficha["tipos"]
        fechas = [c for c, tipo in tipos.items() if tipo == "fecha"]
        # Los decimales se leen como texto y se pasan después: así no cambia ni el último
        decimales = [c for c, tipo in tipos.items() if tipo == "float64"]
        df = pd.read_csv(self._fichero(nombre), parse_dates=fechas, keep_default_na=False,
                         na_values=[""], dtype={c: "str" if c in decimales else tipo
                                                for c, tipo in tipos.items() if c not in fechas})
        df = df.astype({c: "float64" for c in decimales})
        sin_huecos = [c for c, tipo in tipos.items()
                      if tipo == "str" and c not in ficha["con_huecos"]]
        return df.fillna({c: "" for c in sin_huecos})

    def revisar(self, maximo=300):
        """Compara lo guardado con lo que publican hoy las fuentes, con auditar().

        «distinto» son los datos que la fuente ha revisado desde que se guardaron. Para verlos
        uno a uno: auditar(estudio.datos("paro")).datos()
        """
        filas = []
        for nombre, ficha in self._indice.items():
            df = self.datos(nombre)
            if {"fuente", "periodo", "fecha", "valor"} <= set(df.columns):
                cuenta = auditar(df, maximo).datos()["resultado"].value_counts()
            else:
                cuenta = pd.Series({"sin comprobar": len(df)})
            filas.append({"nombre": nombre, "guardado": ficha["guardado"],
                          **cuenta.reindex(RESULTADOS, fill_value=0)})
        return pd.DataFrame(filas, columns=["nombre", "guardado", *RESULTADOS])

    def _fichero(self, nombre):
        return self.carpeta / f"{nombre}.csv"


def _tipo(columna):
    if pd.api.types.is_datetime64_any_dtype(columna):
        return "fecha"
    if pd.api.types.is_numeric_dtype(columna):
        return str(columna.dtype)
    return "str"
