"""Comprueba unos datos contra su fuente y enseña el camino de cada uno, del origen al final."""
import re
from datetime import datetime

import pandas as pd

from .agregador import CLAVES, PERIODOS, Agregador
from .banco_espana import BancoEspana
from .eurostat import Eurostat
from .ine import INE

FUENTES = {"INE": INE, "Eurostat": Eurostat, "Banco de España": BancoEspana}
# "INE, tabla 2852", que es lo que pone datos() en la columna 'fuente'
FUENTE = re.compile(f"({'|'.join(FUENTES)}), (tabla|serie|cuadro) (.+)")
# Los cálculos de Agregador. Con un hueco no hay resultado
CALCULOS = {"media": lambda v: v.mean(skipna=False), "suma": lambda v: v.sum(skipna=False),
            "ultimo": lambda v: v.iloc[-1]}
# Columnas de datos() que no dicen qué mide el dato
APARTE = {"fecha", "periodo", "valor", "unidad", "escala", "estado", "secreto", "serie_id",
          "fuente", "tabla", "nombre", "territorio"}


def auditar(datos, maximo=300, http=None):
    """Busca cada dato en su fuente, por un camino distinto del de datos(), y lo compara.

    datos: lo que devuelve datos(), aunque lo hayas filtrado o guardado en un CSV, o un
           Agregador entero
    maximo: si hay más datos, se comprueban esos, elegidos al azar. None, para todos

    Un dato puede salir como "coincide", "distinto", "no encontrado" (la fuente no tiene uno
    así por el otro camino) o "sin comprobar" (la fuente no tiene otro camino).

    auditoria = auditar(df)
    auditoria              # cuántos coinciden
    auditoria.datos()      # uno a uno, con lo que publica la fuente y dónde verlo
    auditoria.camino(1)    # todos los pasos de un dato, desde el origen
    auditoria.guardar("auditoria.xlsx")
    """
    if isinstance(datos, Agregador):
        finales, partes = _de_un_dataset(datos)
    else:
        finales, partes = _de_una_tabla(datos)
    total = len(finales)
    if maximo and total > maximo:
        finales = finales.sample(maximo, random_state=1).sort_index()
        partes = partes[partes["numero"].isin(finales.index)]

    partes, abiertas = _buscar_en_la_fuente(partes.reset_index(drop=True), http)
    return Auditoria(_comparar(finales, partes), partes, abiertas, total)


class Auditoria:
    def __init__(self, finales, partes, abiertas, total):
        """partes: los datos de la fuente con los que se ha hecho cada dato final
        abiertas: {fuente: su tabla o serie, o por qué no se puede comprobar}
        """
        self.fecha = datetime.now()
        self.total = total
        self._finales = finales
        self._partes = partes
        self._abiertas = abiertas

    def __repr__(self):
        cuenta = self._finales["resultado"].value_counts()
        texto = f"Auditoría del {self.fecha:%d/%m/%Y a las %H:%M}\n"
        if len(self._finales) < self.total:
            texto += f"Comprobados {len(self._finales)} de {self.total} datos, al azar\n"
        texto += "\n".join(f"  {n} {resultado}" for resultado, n in cuenta.items())
        motivos = [f"\n{fuente}: {motivo}" for fuente, motivo in self._abiertas.items()
                   if isinstance(motivo, str)]
        return texto + "".join(motivos)

    def datos(self):
        """Cada dato con lo que publica la fuente. El número sirve para camino()."""
        return self._finales

    def camino(self, numero):
        """Todos los pasos de un dato: quién lo publica, dónde verlo y qué se hizo con él."""
        if numero not in self._finales.index:
            raise ValueError(f"No hay dato número {numero}. Míralos con datos().")
        final = self._finales.loc[numero]
        partes = self._partes[self._partes["numero"] == numero]
        pasos = []
        for fuente, suyas in partes.groupby("fuente", sort=False):
            abierta = self._abiertas[fuente]
            if isinstance(abierta, str):
                pasos += [("de dónde sale", fuente), ("sin comprobar", abierta)]
                continue
            origen = abierta.origen()
            pasos += [("quién lo publica", origen["fuente"]),
                      ("de dónde sale", f"{origen['tipo']} {origen['id']}. {origen['nombre']}"),
                      ("página", abierta.enlace()),
                      ("qué mide", _que_mide(suyas.iloc[0]))]
            for parte in suyas.itertuples():
                pasos.append((f"descargado, {parte.periodo}",
                              f"{parte.valor:.12g} {_texto(parte)}".strip()))
                if pd.notna(parte.ver_en):
                    pasos += [("publicado", f"{parte.publicado:.12g}"),
                              ("dónde verlo", parte.ver_en)]
        if final.get("calculo"):
            pasos.append(("cálculo", f"{final['calculo']} de {len(partes)} datos"))
        pasos += [("dato final", f"{final['valor']:.12g}"), ("resultado", final["resultado"])]
        return pd.DataFrame(pasos, columns=["paso", "detalle"])

    def guardar(self, ruta):
        """Un Excel con el resumen, los datos finales y los de la fuente."""
        fuentes = [(fuente, abierta if isinstance(abierta, str) else abierta.enlace())
                   for fuente, abierta in self._abiertas.items()]
        with pd.ExcelWriter(ruta) as libro:
            pd.DataFrame({"resumen": repr(self).splitlines()}).to_excel(
                libro, sheet_name="resumen", index=False)
            self._finales.to_excel(libro, sheet_name="datos", index_label="numero")
            self._partes.drop(columns="margen").to_excel(libro, sheet_name="origen", index=False)
            pd.DataFrame(fuentes, columns=["fuente", "página"]).to_excel(
                libro, sheet_name="fuentes", index=False)


# --- pasos de auditar() ---

def _de_una_tabla(df):
    """Cada dato final es el mismo de la fuente, sin ningún cálculo."""
    faltan = {"fuente", "periodo", "fecha", "valor"} - set(df.columns)
    if faltan:
        raise ValueError(f"Falta {', '.join(sorted(faltan))}. Audita lo que devuelve datos(), "
                         "antes de darle la vuelta o de quitarle columnas.")
    # De un CSV, las fechas y los años no vuelven igual que se guardaron
    df = df.assign(fecha=pd.to_datetime(df["fecha"]), periodo=df["periodo"].astype(str),
                   valor=pd.to_numeric(df["valor"]))
    df.index = pd.RangeIndex(1, len(df) + 1)
    finales = df[[*_variables(df), "periodo", "valor", "fuente"]].copy()
    return finales, df.assign(numero=df.index)


def _de_un_dataset(base):
    """Cada casilla llena del dataset, y los datos de la fuente que van en ella."""
    casillas = base.datos().melt([*CLAVES, "periodo"], var_name="columna", value_name="valor")
    casillas = casillas.dropna(subset="valor").reset_index(drop=True)
    casillas.index += 1
    como = base.fuentes().set_index("columna")["como"]
    casillas["calculo"] = casillas["columna"].map(como)

    partes = []
    for columna, filas in base.partes().items():
        inicio = filas["fecha"].dt.to_period(PERIODOS[base.periodo]).dt.start_time
        suyas = casillas[casillas["columna"] == columna].reset_index(names="numero")
        partes.append(filas.assign(inicio=inicio).merge(
            suyas[["numero", "territorio_codigo", "fecha"]].rename(columns={"fecha": "inicio"}),
            on=["territorio_codigo", "inicio"]).drop(columns="inicio"))
    return casillas.drop(columns=["territorio_codigo", "fecha"]), pd.concat(partes)


def _buscar_en_la_fuente(partes, http):
    """Añade 'publicado', 'margen' y 'ver_en' a cada fila."""
    abiertas, encontradas = {}, []
    for fuente, filas in partes.groupby("fuente"):
        datos = FUENTE.fullmatch(fuente)
        if datos is None:
            abiertas[fuente] = ("no se puede comprobar solo, porque está calculado con microdatos "
                                "o su fuente no tiene otra vía. Hay que mirarlo a mano")
            continue
        siglas, tipo, id = datos.groups()
        # Al Banco se le piden los cuadros y las series de la misma manera
        abrir = "tabla" if tipo == "cuadro" else tipo
        abiertas[fuente] = getattr(FUENTES[siglas](http), abrir)(id)
        encontradas.append(abiertas[fuente].publicado(filas))
    vacia = pd.DataFrame(columns=["publicado", "margen", "ver_en"])
    return partes.join(pd.concat(encontradas) if encontradas else vacia), abiertas


def _comparar(finales, partes):
    """Repite el cálculo con lo publicado y mira si sale lo mismo."""
    grupos = partes.sort_values("fecha").groupby("numero")
    calculo = finales.get("calculo", pd.Series("", finales.index)).replace("", "ultimo")
    rehecho = pd.Series({n: CALCULOS[calculo[n]](g["publicado"]) for n, g in grupos}, dtype=float)
    margen = pd.Series({n: g["margen"].sum() for n, g in grupos}, dtype=float)
    # Los decimales de un ordenador no son exactos: 0,1 + 0,2 no da 0,3
    margen += rehecho.abs() * 1e-9

    a_mano = grupos["fuente"].agg(lambda f: not all(map(FUENTE.fullmatch, f)))
    faltan = grupos["ver_en"].agg(lambda v: v.isna().any())
    iguales = (finales["valor"] - rehecho).abs() <= margen
    sin_dato = finales["valor"].isna() & rehecho.isna()
    resultado = (iguales | sin_dato).map({True: "coincide", False: "distinto"})
    resultado[faltan] = "no encontrado"
    resultado[a_mano] = "sin comprobar"
    finales.insert(finales.columns.get_loc("valor") + 1, "publicado", rehecho)
    return finales.assign(resultado=resultado, ver_en=grupos["ver_en"].last())


# --- textos ---

def _variables(df):
    return [c for c in df.columns if c not in APARTE and not c.endswith("_codigo")]


def _que_mide(fila):
    textos = [f"{v}: {fila[v]}" for v in _variables(fila.to_frame().T)
              if v not in ("numero", "publicado", "margen", "ver_en") and pd.notna(fila[v])]
    if "nombre" in fila.index and pd.notna(fila["nombre"]):
        textos.insert(0, fila["nombre"])
    return "; ".join(textos)


def _texto(parte):
    valores = [getattr(parte, columna, "") for columna in ("unidad", "escala", "estado")]
    return " ".join(v for v in valores if isinstance(v, str) and v)
