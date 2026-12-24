"""Junta datos de varias fuentes en un solo dataset, sin perder de dónde sale cada uno."""
import pandas as pd

from .comun.fuente import unidad_de
from .comun.territorio import NIVELES, territorios
from .comun.tiempo import DIAS, frecuencia

PERIODOS = {"anual": "Y", "trimestral": "Q", "mensual": "M"}
RESUMIR = {"media": "mean", "suma": "sum", "ultimo": "last"}
CLAVES = ["territorio_codigo", "territorio", "fecha"]
# No distinguen un dato de otro
APARTE = {"fecha", "periodo", "valor", "unidad", "escala", "estado", "secreto", "serie_id",
          "fuente", "tabla"}


class Agregador:
    """Una fila por territorio y periodo, y una columna por cada dato que se añade.

    base = Agregador(territorio="comunidad", periodo="anual")
    base.anadir("paro", paro.datos({"Sexo": "Ambos sexos", ...}), como="media")
    base.anadir("poblacion", poblacion.datos({"Sexo": "Total"}))
    base.datos()        # el dataset
    base.fuentes()      # de dónde sale cada columna
    """

    def __init__(self, territorio="pais", periodo="anual"):
        if territorio not in NIVELES:
            raise ValueError(f"'territorio' puede ser: {', '.join(NIVELES)}.")
        if periodo not in PERIODOS:
            raise ValueError(f"'periodo' puede ser: {', '.join(PERIODOS)}.")
        self.territorio = territorio
        self.periodo = periodo
        self._columnas = {}
        self._fuentes = {}
        self._partes = {}

    def __repr__(self):
        return (f"Agregador por {self.territorio}, {self.periodo}: "
                f"{', '.join(self._columnas) or 'vacío'}")

    def anadir(self, nombre, df, como=None, valor="valor", fuente=None, territorio=None):
        """Añade una columna al dataset, o la cambia si ya existe.

        nombre: cómo se va a llamar la columna
        df: lo que devuelve datos(), o un DataFrame tuyo con 'fecha' o 'periodo'
        como: "media", "suma" o "ultimo". Hace falta si los datos tienen más detalle que el
              dataset, como el paro trimestral en un dataset anual
        valor: la columna que tiene el dato
        fuente: de dónde sale, si el DataFrame no trae la columna 'fuente'
        territorio: de dónde son los datos, si no lo dicen: "España"
        """
        df = df.dropna(subset=[valor])
        if fuente is None:
            if "fuente" not in df.columns:
                raise ValueError("Falta la fuente: escríbela en 'fuente', o usa cita() de la "
                                 "tabla o encuesta de la que salen los datos.")
            fuente = "; ".join(df["fuente"].unique())
        fuente = fuente.removeprefix("Fuente: ")
        if "fecha" not in df.columns:
            df = df.assign(fecha=[pd.Period(str(p).replace("T", "Q").replace("M", "-")).start_time
                                  for p in df["periodo"]])
        elif "periodo" not in df.columns:
            df = df.assign(periodo="")

        filas, sin_usar = self._elegir_territorio(df, territorio)
        self._comprobar_repetidos(filas, valor)
        cada = frecuencia(filas)
        columna = self._llevar_al_periodo(filas, valor, cada, como)
        if columna.empty:
            raise ValueError(f"«{nombre}» no tiene ningún periodo completo.")
        self._columnas[nombre] = columna.rename(nombre)
        self._partes[nombre] = filas.assign(valor=filas[valor], fuente=filas.get("fuente", fuente))
        self._fuentes[nombre] = {
            "columna": nombre, "fuente": fuente, "unidad": unidad_de(filas),
            "frecuencia": cada, "como": como or "", "sin_usar": ", ".join(sin_usar)}
        return self

    def datos(self):
        """El dataset. Donde una fuente no tiene dato, la casilla queda vacía."""
        if not self._columnas:
            raise ValueError("Todavía no hay datos. Empieza con anadir().")
        df = pd.concat(self._columnas.values(), axis=1).sort_index().reset_index()
        periodos = pd.PeriodIndex(df["fecha"], freq=PERIODOS[self.periodo]).astype(str)
        df.insert(3, "periodo", periodos.str.replace("Q", "T"))
        return df

    def fuentes(self):
        """De dónde sale cada columna, su unidad y qué se ha hecho con ella.

        'sin_usar' son los territorios que no caben en el dataset, como «Extranjero».
        """
        return pd.DataFrame(self._fuentes.values())

    def partes(self):
        """{columna: los datos de la fuente con los que se ha hecho}, para auditarla."""
        return self._partes

    def guardar(self, ruta):
        """Un Excel con los datos en una hoja y las fuentes en otra."""
        with pd.ExcelWriter(ruta) as libro:
            self.datos().to_excel(libro, sheet_name="datos", index=False)
            self.fuentes().to_excel(libro, sheet_name="fuentes", index=False)

    # --- pasos de anadir() ---

    def _elegir_territorio(self, df, territorio):
        """Las filas que son del nivel del dataset. Las demás no se suman ni se reparten."""
        if territorio:
            df = df.assign(territorio=territorio)
        lugares = territorios(df)
        if lugares["nivel"].isna().all():
            raise ValueError("No sé de qué territorio son estos datos. Dilo con "
                             "territorio=\"España\", por ejemplo.")
        elegidas = lugares["nivel"] == self.territorio
        if not elegidas.any():
            hay = ", ".join(lugares["nivel"].dropna().unique())
            raise ValueError(f"El dataset es por {self.territorio} y estos datos son por {hay}. "
                             "Hace falta una tabla con ese nivel.")
        desconocidas = df[lugares["nivel"].isna()]
        columnas = [c for c in df.columns if df[c].isin(lugares["nombre"].dropna()).any()]
        sin_usar = sorted({str(v) for c in columnas[:1] for v in desconocidas[c].dropna()})
        lugares = lugares[elegidas]
        return df[elegidas].assign(territorio_codigo=lugares["codigo"],
                                   territorio=lugares["nombre"]), sin_usar

    def _comprobar_repetidos(self, df, valor):
        """Solo puede haber un dato por territorio y fecha. Si no, falta algún filtro."""
        if not df.duplicated(CLAVES).any():
            return
        sobran = [c for c in df.columns if c not in APARTE | {valor, *CLAVES}
                  and not c.endswith("_codigo")
                  and df.groupby(CLAVES)[c].nunique(dropna=False).max() > 1]
        detalle = "; ".join(f"«{c}» tiene {', '.join(map(str, df[c].unique()[:4]))}"
                            for c in sobran) or "hay filas iguales"
        raise ValueError("Hay varios datos para el mismo territorio y fecha. Elige uno con los "
                         f"filtros de datos(): {detalle}.")

    def _llevar_al_periodo(self, df, valor, cada, como):
        periodo = df["fecha"].dt.to_period(PERIODOS[self.periodo])
        if cada and DIAS[cada] > DIAS[self.periodo]:
            raise ValueError(f"Los datos son de frecuencia {cada}, y el dataset, {self.periodo}. "
                             "No se pueden repartir: usa un periodo más largo.")
        if not cada or cada == self.periodo:
            grupos = df.assign(fecha=periodo.dt.start_time).groupby(CLAVES)[valor]
            return grupos.first()
        if como not in RESUMIR:
            raise ValueError(f"Los datos son de frecuencia {cada}, y el dataset, {self.periodo}. "
                             "Di qué hacer: como=\"media\", \"suma\" o \"ultimo\".")
        df = df.assign(inicio=df["fecha"], fecha=periodo.dt.start_time, fin=periodo.dt.end_time)
        grupos = df.sort_values("inicio").groupby(CLAVES)
        resumen = grupos.agg(dato=(valor, RESUMIR[como]), primero=("inicio", "min"),
                             ultimo=("inicio", "max"), fin=("fin", "first"), datos=(valor, "size"))
        # Un año a medias no se compara con uno entero: se deja vacío
        empieza = resumen.index.get_level_values("fecha")
        margen = 7   # días: las series diarias no tienen fines de semana ni festivos
        largo = DIAS[cada] + 3
        completo = ((resumen["primero"] - empieza).dt.days <= margen) & (
            (resumen["fin"] - resumen["ultimo"]).dt.days <= largo + margen)
        if cada in ("mensual", "trimestral", "semestral"):
            esperados = round(DIAS[self.periodo] / DIAS[cada])
            completo &= resumen["datos"] >= {13: 12}.get(esperados, esperados)
        return resumen.loc[completo, "dato"]
