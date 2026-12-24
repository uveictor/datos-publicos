"""Permite que otra IA use la librería, por el protocolo MCP.

Las principales, en el orden en que se usan: que_usar o tema, buscar, describir, descargar y
comprobar. Aparte están mapa y situar, que necesitan geopandas. Los microdatos no están: hay
que ponderarlos, y es fácil que una IA lo haga mal.
"""
import io
import os
from functools import wraps

import pandas as pd
from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from datos_publicos import (
    INE,
    SEPE,
    BancoEspana,
    Eurostat,
    Inundaciones,
    Mapas,
    MinisterioVivienda,
    SeguridadSocial,
    Temas,
    auditar,
)

os.environ.setdefault("MPLBACKEND", "Agg")   # los mapas se pintan sin abrir ventanas
MAXIMO_FILAS = 200   # más no le caben a un modelo pequeño

servidor = MCPServer("datos_publicos", instructions="""
Datos oficiales de España y Europa. Sigue siempre este orden:
1. tema: si preguntan por empleo, precios, salarios, poblacion, vivienda, hipotecas u hogar,
   da las tablas ya elegidas. Si no está ahí, buscar, con pocas palabras: "paro por provincias".
2. describir: mira qué variables tiene y cómo se escriben sus valores.
3. descargar: pide solo lo que necesitas, con filtros y fechas.
4. comprobar: antes de dar una cifra importante, con los mismos filtros que en descargar.
No inventes identificadores ni valores: usa los que devuelven buscar y describir.
Si hay un error, el mensaje dice qué opciones hay. Corrige y repite.
Di siempre la fuente, que viene en cada respuesta, junto a las cifras.
""")

FUENTES = {"ine": INE(), "eurostat": Eurostat(), "banco_espana": BancoEspana(),
           "vivienda": MinisterioVivienda(), "sepe": SEPE(),
           "seguridad_social": SeguridadSocial()}
# Cómo las llama el índice de temas
EN_TEMAS = {"INE": "ine", "Eurostat": "eurostat", "Banco de España": "banco_espana",
            "Ministerio de Vivienda": "vivienda", "SEPE": "sepe",
            "Seguridad Social": "seguridad_social"}


def herramienta(funcion):
    """La ofrece a la IA y le pasa los errores, que dicen cómo corregir la petición."""
    @wraps(funcion)
    def con_errores(*args, **opciones):
        try:
            return funcion(*args, **opciones)
        except Exception as error:
            raise ToolError(str(error)) from error
    return servidor.tool()(con_errores)


@herramienta
def que_usar(fuente: str) -> str:
    """Qué se puede hacer con una fuente: "ine", "eurostat", "banco_espana",
    "vivienda", "sepe" o "seguridad_social".

    ine: España, con provincias y municipios. Población, empleo, precios, hogares...
    eurostat: todos los países de Europa y sus regiones, para comparar.
    banco_espana: tipos de interés y de cambio, crédito, deuda pública, balanza de pagos.
    vivienda: precios, alquiler, compraventas, suelo y obra nueva, por provincias o municipios.
    sepe: paro registrado y contratos de cada municipio, mes a mes.
    seguridad_social: afiliados por provincia, sexo, edad, régimen, actividad y país,
    y bases de cotización, que se parecen al sueldo.
    """
    return _fuente(fuente).info().to_csv(index=False)


@herramienta
def tema(nombre: str = "") -> str:
    """Las tablas y series más útiles de un tema, ya elegidas. Sin nombre, qué temas hay.

    nombre: "empleo", "precios", "salarios", "poblacion", "vivienda", "hipotecas" u "hogar"
    Con la fuente y el id de cada una se usan describir y descargar.
    """
    if not nombre:
        return Temas().info().drop(columns="ejemplo").to_csv(index=False)
    lista = Temas().ver(nombre).lista
    # Los microdatos y las zonas inundables no se abren con describir ni descargar
    lista = lista[lista["abre"].isin(["tabla", "serie"])]
    return lista.assign(fuente=lista["fuente"].map(EN_TEMAS)).to_csv(index=False)


@herramienta
def buscar(fuente: str, frase: str) -> str:
    """Busca tablas y series con palabras corrientes, en español.

    El identificador está en la columna 'abrir': ine.tabla(2852) es la tabla 2852.
    """
    resultados = _fuente(fuente).buscar(frase)
    return resultados.lista.to_csv() if len(resultados) else repr(resultados)


@herramienta
def describir(fuente: str, id: str, variable: str = "") -> str:
    """Las variables de una tabla o serie. Con una variable, los valores que admite.

    id: el número de la tabla o el identificador de la serie
    """
    datos = _fuente(fuente).abrir(id)
    info = datos.info(variable) if variable else datos.info()
    return f"{datos.cita()}\n\n{info.head(MAXIMO_FILAS).to_csv(index=False)}"


@herramienta
def descargar(fuente: str, id: str, filtros: dict[str, str | list[str]] | None = None,
              desde: str = "", hasta: str = "", ultimos: int = 0) -> str:
    """Los datos de una tabla o serie, con su fuente.

    filtros: {"Sexo": "Total", "Provincias": ["Madrid", "Sevilla"]}. Las series no llevan.
    desde, hasta: "2020" o "2020-03"
    ultimos: solo los periodos más recientes. 1 es el último dato
    """
    datos, df = _pedir(fuente, id, filtros, desde, hasta, ultimos)
    aviso = ""
    if len(df) > MAXIMO_FILAS:
        aviso = (f"\nSolo van {MAXIMO_FILAS} de {len(df)} filas. Añade filtros o fechas "
                 "antes de sacar conclusiones.")
    # Los códigos y lo que no cambia ocupan sitio y no ayudan a leer
    columnas = [c for c in df.columns if not c.endswith("_codigo") and c not in ("fecha", "fuente")]
    return f"{datos.cita()}{aviso}\n\n{df[columnas].head(MAXIMO_FILAS).to_csv(index=False)}"


@herramienta
def comprobar(fuente: str, id: str, filtros: dict[str, str | list[str]] | None = None,
              desde: str = "", hasta: str = "", ultimos: int = 0) -> str:
    """Vuelve a buscar las cifras en su fuente por otro camino, y dice si coinciden.

    Se usa con los mismos valores que descargar. Mira como mucho 50 cifras. 'ver_en' es la
    dirección en la que una persona puede ver cada una.
    """
    datos, df = _pedir(fuente, id, filtros, desde, hasta, ultimos)
    auditoria = auditar(df, maximo=50)
    return f"{datos.cita()}\n\n{auditoria}\n\n{auditoria.datos().to_csv(index=False)}"


@herramienta
def mapa(fuente: str, id: str, titulo: str, filtros: dict[str, str | list[str]] | None = None,
         periodo: str = "") -> Image:
    """Una imagen con cada país, comunidad, provincia o municipio del color de su dato.

    filtros: los necesarios para que quede un solo dato por territorio
    periodo: "2024". Sin nada, el último
    """
    from matplotlib import pyplot as plt  # aquí, porque es opcional
    _, df = _pedir(fuente, id, filtros, periodo, periodo, 0 if periodo else 1)
    grafico = Mapas().pintar(df, titulo=titulo)
    imagen = io.BytesIO()
    grafico.figure.savefig(imagen, format="png", bbox_inches="tight", dpi=120)
    plt.close(grafico.figure)
    return Image(data=imagen.getvalue(), format="png")


@herramienta
def situar(latitud: float, longitud: float) -> str:
    """En qué municipio de España está un punto, y si es zona inundable.

    El periodo es cada cuántos años de media se espera la inundación: 10 es el mayor riesgo.
    Vacío no quiere decir que no se inunde: solo están los tramos estudiados. Dilo siempre.
    """
    punto = pd.DataFrame({"latitud": [latitud], "longitud": [longitud]})
    lugar = Mapas().situar(punto).iloc[0]
    if pd.isna(lugar["territorio"]):
        raise ValueError("Ese punto no está en España. ¿Están cambiadas latitud y longitud?")
    inundaciones = Inundaciones()
    periodos = {origen: inundaciones.situar(punto, origen=origen)["periodo_inundacion"].iloc[0]
                for origen in ("rio", "mar")}
    riesgo = "\n".join(f"Inundación por {'río' if origen == 'rio' else 'mar'}: " + (
        "fuera de las zonas estudiadas" if pd.isna(anyos) else f"cada {anyos} años")
        for origen, anyos in periodos.items())
    return (f"Municipio: {lugar['territorio']} ({lugar['territorio_codigo']})\n{riesgo}\n"
            "Fuente: INE y Ministerio para la Transición Ecológica (MITECO).")


def _pedir(fuente, id, filtros, desde, hasta, ultimos):
    """La tabla o serie, y sus datos."""
    datos = _fuente(fuente).abrir(id)
    opciones = {"desde": desde or None, "hasta": hasta or None, "ultimos": ultimos or None}
    if filtros:
        opciones["filtros"] = filtros
    return datos, datos.datos(**opciones)


def _fuente(nombre):
    if nombre.lower() not in FUENTES:
        raise ValueError(f"No existe la fuente «{nombre}». Hay: {', '.join(FUENTES)}.")
    return FUENTES[nombre.lower()]


if __name__ == "__main__":
    servidor.run()
