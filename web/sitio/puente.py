"""Une la página con la librería. Se ejecuta en el navegador, con Pyodide.

La página escribe código Python y aquí se ejecuta tal cual. Este fichero solo adapta lo que
en un navegador es distinto y convierte los resultados en algo que la página sepa mostrar.
"""
import ast
import base64
import contextlib
import functools
import io
import json
import re
import warnings
from datetime import date
from pathlib import Path

import pandas as pd
import requests

import datos_publicos
from datos_publicos import auditoria
from datos_publicos.banco_espana import serie as series_bde
from datos_publicos.banco_espana.api import URL as URL_BDE
from datos_publicos.comun import varias
from datos_publicos.comun.fuente import ConFuente, unidad_de
from datos_publicos.comun.http import ClienteHTTP, NoEncontrado
from datos_publicos.comun.resultados import Resultados
from datos_publicos.comun.territorio import territorios
from datos_publicos.comun.texto import normalizar
from datos_publicos.eurostat.api import URL as URL_EUROSTAT
from datos_publicos.ine import encuesta, publicado
from datos_publicos.inundaciones import cliente as inundaciones
from datos_publicos.mapas.api import SECCIONES
from datos_publicos.ministerio_vivienda.api import URL as URL_VIVIENDA
from datos_publicos.seguridad_social import api as seguridad_social
from datos_publicos.sepe.api import URL as URL_SEPE
from datos_publicos.sepe.tabla import NOMBRES as TABLAS_SEPE

CON_COPIA = (URL_BDE, URL_VIVIENDA, f"{URL_EUROSTAT}/catalogue/")
# Las empresas y asociaciones que elaboran series del Banco de España, como las nombra su catálogo
EMPRESAS = re.compile("EMMI|EURIBOR|REUTERS|REFINITIV|BLOOMBERG|BOOMBERG|DATASTREAM|ECONOMIST|"
                      "BOLSA|IBEX|MEFF|AIAF|BRITISH BANKERS|IDEALISTA|FOTOCASA|TASACI[OÓ]N|ANFAC|"
                      "UNESID|NOTARIADO|REGISTRADORES|RED EL[EÉ]CTRICA", re.IGNORECASE)
MAXIMO_FILAS = 500     # las que se enseñan. Al descargar van todas
MAXIMO_LINEAS = 8      # más colores no se distinguen
MAXIMO_BARRAS = 20
# Las fuentes, como las llama la página, y su clase en la librería
FUENTES = {"ine": "INE", "eurostat": "Eurostat", "bde": "BancoEspana",
           "vivienda": "MinisterioVivienda", "sepe": "SEPE"}
# No distinguen una línea de otra en un gráfico
APARTE = {"fecha", "periodo", "valor", "estado", "secreto", "fuente", "serie_id"}
GRADOS = "+proj=unitconvert +xy_in=rad +xy_out=deg"
# WGS84 y ETRS89 se diferencian en menos de un metro, y aquí se toman por iguales
PROYECCIONES = {
    "EPSG:4326": GRADOS, "EPSG:4258": GRADOS,
    "EPSG:3857": "+proj=webmerc +ellps=WGS84",
    "EPSG:3035": "+proj=laea +lat_0=52 +lon_0=10 +x_0=4321000 +y_0=3210000 +ellps=GRS80",
    "EPSG:4083": "+proj=utm +zone=28 +ellps=GRS80",
    **{f"EPSG:258{zona}": f"+proj=utm +zone={zona} +ellps=GRS80" for zona in (28, 29, 30, 31)}}
# Siempre se ven, aunque valgan lo mismo en todas las filas
SIEMPRE = {"fecha", "periodo", "valor", "publicado", "resultado"}
ultimos = {}           # los DataFrame que se están viendo, para ordenarlos y descargarlos


# --- lo que en un navegador es distinto ---

def instalar(copias, servidor=""):
    """copias: la dirección de la carpeta con los ficheros que no se pueden pedir
    servidor: la de construir.py --abrir, que pide las secciones censales. Publicada, no hay
    """
    original, original_json = ClienteHTTP.get_bytes, ClienteHTTP.get_json

    def get_bytes(self, url, refrescar=False):
        if url.startswith(CON_COPIA):
            url = f"{copias}/{url.split('?')[0].rsplit('/', 1)[-1]}"
        try:
            return original(self, url, refrescar)
        except requests.ConnectionError:
            # En enero, el SEPE no tiene el fichero del año, y su aviso no llega al navegador
            if url.startswith(URL_SEPE) and f"_{date.today().year}_" in url:
                raise NoEncontrado(url) from None
            raise

    def get_json(self, url, params=None, refrescar=False):
        if url.startswith(SECCIONES):
            if not servidor:
                raise ValueError("El INE no deja descargar las secciones censales desde una página "
                                 "web. Copia este código y ejecútalo en tu ordenador, o abre allí "
                                 "la página con: python web/construir.py --abrir")
            url = url.replace(SECCIONES, f"{servidor}/secciones")
        return original_json(self, url, params, refrescar)

    ClienteHTTP.get_bytes, ClienteHTTP.get_json = get_bytes, get_json
    for modulo in (varias, publicado, inundaciones):
        modulo.ThreadPoolExecutor = _UnoAUno
    encuesta.abrir_zip = _sin_microdatos
    seguridad_social._enviar = _sin_formularios
    series_bde.ordenar = functools.partial(_si_se_puede_publicar, series_bde.ordenar)
    # Leer los catálogos tarda: se aprovechan de una ejecución a otra
    for nombre in FUENTES.values():
        setattr(datos_publicos, nombre, functools.cache(getattr(datos_publicos, nombre)))
    auditoria.FUENTES.update({siglas: lambda http, clase=clase: getattr(datos_publicos, clase)()
                              for siglas, clase in (("INE", "INE"), ("Eurostat", "Eurostat"),
                                                    ("Banco de España", "BancoEspana"))})


class _UnoAUno(contextlib.nullcontext):
    """En el navegador no hay hilos: las peticiones van una detrás de otra."""

    def __init__(self, hilos=None):
        super().__init__()

    def __enter__(self):
        return self

    def map(self, funcion, valores):
        return map(funcion, valores)


def _sin_microdatos(url, sesion):
    raise ValueError("El INE no deja descargar los microdatos desde una página web. Copia este "
                     "código y ejecútalo en tu ordenador, con la librería instalada.")


def _sin_formularios(sesion, ruta, campos):
    raise ValueError("La Seguridad Social no deja descargar sus datos desde una página web. Copia "
                     "este código y ejecútalo en tu ordenador, con la librería instalada.")


def es_de_empresa(ficha):
    """Si una serie del Banco de España la elabora una empresa. A veces solo lo dice el nombre."""
    return bool(EMPRESAS.search(ficha["fuente"] or ficha["nombre"]))


def _si_se_puede_publicar(ordenar, cuadro, ficha, *fechas):
    """De la copia publicada, construir.py quita las series que son de una empresa."""
    if ficha["id"] not in cuadro.columns and es_de_empresa(ficha):
        raise ValueError(f"Esta serie es de {ficha['fuente'] or 'una empresa'}, y no se puede "
                         "volver a publicar aquí. Copia este código y ejecútalo en tu ordenador, "
                         "con la librería instalada.")
    return ordenar(cuadro, ficha, *fechas)


def instalar_mapas():
    """Cambia cómo proyecta geopandas. Al buscar la mejor forma de pasar de un sistema de
    coordenadas a otro, pyproj se rompe en el navegador. Si se le dice cuál usar, no.
    Tampoco puede guardar los que ya ha usado: al compararlos se rompe igual.
    """
    import geopandas.array
    geopandas.array.TransformerFromCRS = transformador


def transformador(de, a, always_xy=True):
    from pyproj import Transformer
    return Transformer.from_pipeline(f"+proj=pipeline {_paso(de, '+inv ')} {_paso(a, '')}")


def _paso(crs, inverso):
    codigo = str(getattr(crs, "srs", crs)).upper()
    if codigo not in PROYECCIONES:
        raise ValueError(f"En el navegador no se puede usar el sistema de coordenadas {codigo}. "
                         f"Usa uno de estos o ejecuta el código en tu ordenador: "
                         f"{', '.join(PROYECCIONES)}.")
    return f"+step {inverso}{PROYECCIONES[codigo]}"


# --- lo que pide la página ---

def ejecutar(codigo, cual="datos"):
    """Ejecuta el código. Como en un notebook, enseña lo que valga la última línea.

    cual: con qué nombre se guarda si es una tabla. La auditoría va aparte de los datos
    """
    antes = _ficheros()
    espacio, impreso = {"__name__": "__main__"}, io.StringIO()
    with contextlib.redirect_stdout(impreso), warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always", UserWarning)
        arbol = ast.parse(codigo, "<código>")
        final = None
        if arbol.body and isinstance(arbol.body[-1], ast.Expr):
            final = ast.Expression(arbol.body.pop().value)
        exec(compile(arbol, "<código>", "exec"), espacio)
        valor = eval(compile(final, "<código>", "eval"), espacio) if final else None
        respuesta = _mostrar(valor, cual)
    respuesta["impreso"] = impreso.getvalue()
    respuesta["avisos"] = [str(a.message) for a in avisos if a.category is UserWarning]
    respuesta["citas"] = _citas(espacio, valor)
    respuesta["ficheros"] = [
        {"nombre": nombre, "base64": base64.b64encode(Path(nombre).read_bytes()).decode()}
        for nombre, cuando in _ficheros().items() if antes.get(nombre) != cuando]
    return respuesta


def buscar(fuente, frase, maximo=20):
    """Lo encontrado, con el identificador de lo que se puede abrir."""
    lista = _fuente(fuente).buscar(frase, maximo=maximo).lista
    return [_resultado(fila) for fila in lista.to_dict("records")]


def describir(fuente, ids):
    """Las variables de una tabla, con sus valores y cómo hay que escribir cada uno."""
    datos = _fuente(fuente).abrir(ids[0] if len(ids) == 1 else ids)
    partes = list(datos) if len(ids) > 1 else [datos]
    primera = partes[0]
    respuesta = {"funcion": "serie" if type(primera).__name__ == "Serie" else "tabla",
                 "ids": [parte.id for parte in partes], "nombre": _nombre(primera),
                 "variables": []}
    if type(primera).__name__ == "Cuadro":
        respuesta["variables"].append({
            "nombre": "series", "descripcion": "Las series del cuadro",
            "valores": primera.info()[["nombre", "id", "id"]].values.tolist()})
    if hasattr(primera, "variables"):
        descripciones = getattr(primera, "_descripciones", None) or {}
        for nombre, valores in primera.variables.items():
            if fuente == "eurostat" and nombre == "freq" and len(valores) == 1:
                continue
            respuesta["variables"].append({
                "nombre": nombre, "descripcion": descripciones.get(nombre, ""),
                "valores": como_se_escriben(valores)})
    return respuesta


def como_se_escriben(valores):
    """[(nombre, lo que se pone en el filtro, código)]

    Es el nombre, salvo que lo tengan varios valores: entonces, el id o el código.
    """
    repetido = valores["nombre"].map(normalizar).duplicated(keep=False)
    otra = valores["codigo"]
    if "id" in valores.columns and pd.api.types.is_integer_dtype(valores["id"]):
        otra = valores["id"]
    return [[nombre, clave if doble else nombre, str(codigo or "")]
            for nombre, clave, doble, codigo in zip(
                valores["nombre"], otra.tolist(), repetido, valores["codigo"].fillna(""))]


def temas(fuente):
    """Por dónde empezar a mirar cuando no se sabe qué buscar: [(clave, nombre, cuántas)]"""
    if fuente == "ine":
        operaciones = _fuente(fuente).operaciones()
        operaciones = operaciones[operaciones["tablas"] > 0].sort_values("nombre")
        claves = operaciones["codigo"].where(operaciones["codigo"] != "", operaciones["nombre"])
        return list(zip(claves, operaciones["nombre"], operaciones["tablas"].tolist()))
    lista = _fuente(fuente).temas()
    return [(tema, tema, int(n)) for tema, n in lista.itertuples(index=False)]


def de_un_tema(fuente, tema):
    """Lo que hay en un tema, con la misma forma que buscar()."""
    origen = _fuente(fuente)
    if fuente == "ine":
        lista, funcion = origen.tablas(tema), "ine.tabla({})"
    elif fuente == "eurostat":
        lista, funcion = origen.tablas(tema=tema), 'eurostat.tabla("{}")'
    else:
        lista, funcion = origen.series(tema=tema), 'bde.serie("{}")'
    return [_resultado({**fila, "abrir": funcion.format(fila["id"])})
            for fila in lista.to_dict("records")]


def todas(fuente):
    """Las tablas de una fuente que tiene pocas, con la misma forma que buscar()."""
    if fuente == "sepe":
        return [_resultado({"nombre": nombre, "abrir": f'sepe.tabla("{id}")'})
                for id, nombre in TABLAS_SEPE.items()]
    return [_resultado({**fila, "abrir": f'vivienda.tabla("{fila["id"]}")'})
            for fila in _fuente(fuente).tablas().to_dict("records")]


def por_temas():
    """{tema: lo que tienen de él todas las fuentes}"""
    claves = {"INE": "ine", "Eurostat": "eurostat", "Banco de España": "bde",
              "Ministerio de Vivienda": "vivienda", "SEPE": "sepe", "MITECO": "inundaciones",
              "Seguridad Social": "seguridad_social"}
    temas, lista = datos_publicos.Temas(), {}
    for tema in temas.info()["tema"]:
        lista[tema] = [
            {"nombre": d.que_mide, "fuente": claves[d.fuente], "funcion": d.abre, "id": d.id,
             "detalle": " · ".join([d.fuente, d.territorio, d.frecuencia])}
            for d in temas.ver(tema).lista.itertuples()]
    return lista


def microdatos(operacion=None):
    """Las operaciones con microdatos o, con una, lo que hay de cada periodo."""
    ine = _fuente("ine")
    if operacion is None:
        return ine.encuestas().to_dict("records")
    archivos = ine.encuestas(operacion)
    return [{"periodo": periodo, "archivos": list(grupo["archivo"])}
            for periodo, grupo in archivos.groupby("periodo", sort=False)]


def ordenar(cual, columna, descendente):
    """Ordena la tabla entera, no solo las filas que se ven, y la devuelve otra vez."""
    df = ultimos[cual]
    nombre = next(c for c in df.columns if str(c) == columna)
    # Una columna con textos y números mezclados no se puede ordenar tal cual
    clave = (lambda c: c.astype(str)) if df[nombre].dtype == object else None
    ultimos[cual] = df.sort_values(nombre, ascending=not descendente, kind="stable", key=clave)
    return _filas(ultimos[cual])


def descargar(cual="datos"):
    """El resultado entero, en CSV. Con la marca que necesita Excel para las tildes."""
    df = ultimos[cual]
    if "geometry" in df.columns:
        return {"nombre": "mapa.geojson", "texto": df.to_json()}
    return {"nombre": f"{cual}.csv", "texto": "\ufeff" + df.to_csv(index=False)}


def explicar(error):
    """El mensaje de un error, que en la librería ya dice cómo arreglarlo."""
    if isinstance(error, requests.HTTPError):
        return f"La fuente ha respondido con un error: {error}"
    if isinstance(error, requests.RequestException):
        return ("El navegador no ha podido descargar los datos. Puede que no haya conexión, que "
                "la fuente no responda o rechace la petición, o que no permita pedirlos desde una "
                "web. Prueba con otros filtros o ejecuta el código en tu ordenador.")
    if isinstance(error, SyntaxError):
        return f"El código está mal escrito en la línea {error.lineno}: {error.msg}"
    if isinstance(error, (ValueError, ImportError)) or type(error).__module__.startswith(
            "datos_publicos"):
        return str(error)
    return f"{type(error).__name__}: {error}"


# --- de Python a la página ---

def _mostrar(valor, cual):
    if isinstance(valor, Resultados):
        valor = valor.lista
    if isinstance(valor, pd.Series):
        valor = valor.to_frame()
    if isinstance(valor, pd.DataFrame):
        if not isinstance(valor.index, pd.RangeIndex):
            # El de una auditoría es el número de cada dato
            valor = (valor.rename_axis("numero") if cual == "auditoria" else valor).reset_index()
        return _tabla(valor, cual)
    figura = getattr(valor, "figure", None)
    if figura is not None:
        imagen = io.BytesIO()
        figura.savefig(imagen, format="png", dpi=160, bbox_inches="tight")
        from matplotlib import pyplot
        pyplot.close("all")
        return {"tipo": "imagen", "png": base64.b64encode(imagen.getvalue()).decode()}
    if isinstance(valor, (list, dict)):
        with contextlib.suppress(TypeError):
            return {"tipo": "texto", "texto": json.dumps(valor, ensure_ascii=False, indent=2)}
    return {"tipo": "texto", "texto": "" if valor is None else str(valor)}


def _filas(df):
    """Las que se enseñan, listas para la página."""
    muestra = pd.DataFrame(df.drop(columns="geometry", errors="ignore").head(MAXIMO_FILAS))
    muestra.columns = [str(c) for c in muestra.columns]
    for columna in muestra.select_dtypes("datetime"):
        muestra[columna] = muestra[columna].dt.strftime("%Y-%m-%d")
    return json.loads(muestra.to_json(orient="values"))


def _iguales(df):
    """{columna: valor} de las que dicen lo mismo en todas las filas."""
    if len(df) < 2:
        return {}
    iguales = {}
    for columna in df.columns.difference([*SIEMPRE, "geometry"], sort=False):
        with contextlib.suppress(TypeError):   # una columna con listas no se puede contar
            if df[columna].nunique(dropna=False) == 1:
                valor = df[columna].iloc[0]
                iguales[str(columna)] = "" if pd.isna(valor) else str(valor)
    return iguales


def _tabla(df, cual):
    ultimos[cual] = df
    muestra = pd.DataFrame(df.drop(columns="geometry", errors="ignore"))
    muestra.columns = [str(c) for c in muestra.columns]
    numericas = [c for c in muestra if pd.api.types.is_numeric_dtype(muestra[c])
                 and not pd.api.types.is_bool_dtype(muestra[c])]
    return {"tipo": "tabla", "filas": len(df), "columnas": list(muestra.columns),
            "numericas": numericas, "datos": _filas(df), "iguales": _iguales(df),
            "fechas": int(df["fecha"].nunique()) if "fecha" in df.columns else 0,
            "grafico": grafico(df), "geo": "geometry" in df.columns,
            "mapa": "valor" in df.columns and bool(territorios(df)["nivel"].notna().any())}


def grafico(df):
    """Lo que hace falta para dibujar unos datos: líneas si hay varias fechas y, si no, barras."""
    if not {"fecha", "valor"} <= set(df.columns) or df["valor"].isna().all():
        return None
    df, nota = df.dropna(subset=["valor"]), ""
    # Personas y porcentajes no caben en el mismo eje
    for columna in ("unidad", "escala", "unit"):
        if columna in df.columns and df[columna].nunique() > 1:
            elegida = df[columna].iloc[0]
            df, nota = df[df[columna] == elegida], f"Solo lo medido en «{elegida}». "
    distinguen = [c for c in df.columns if c not in APARTE and not c.endswith("_codigo")
                  and df[c].nunique() > 1]
    nombres = pd.Series("", index=df.index)
    if distinguen:
        nombres = df[distinguen].fillna("").astype(str).agg(" · ".join, axis=1)
    fechas = df["fecha"].dropna().unique()
    comun = {"unidad": unidad_de(df), "columnas": distinguen}

    if len(fechas) > 1:
        lineas = []
        elegidos = nombres.unique()[:MAXIMO_LINEAS]
        for nombre in elegidos:
            linea = df[nombres == nombre].drop_duplicates("fecha").sort_values("fecha")
            linea = linea.dropna(subset=["fecha"])
            lineas.append({"nombre": nombre, "x": linea["fecha"].dt.strftime("%Y-%m-%d").tolist(),
                           "periodos": linea["periodo"].astype(str).tolist(),
                           "y": linea["valor"].astype(float).tolist()})
        if nombres.nunique() > len(elegidos):
            nota += (f"Se dibujan {len(elegidos)} de {nombres.nunique()}. "
                     "Elige con los filtros cuáles quieres ver.")
        return {"tipo": "lineas", "lineas": lineas, "nota": nota.strip(), **comun}

    if not distinguen:
        return None
    barras = pd.DataFrame({"nombre": nombres, "valor": df["valor"].astype(float)})
    if len(barras) > MAXIMO_BARRAS:
        nota += f"Se dibujan las {MAXIMO_BARRAS} primeras de {len(barras)}."
    barras = barras.head(MAXIMO_BARRAS)
    periodo = str(df["periodo"].iloc[0]) if len(fechas) else ""
    return {"tipo": "barras", "barras": barras.values.tolist(), "periodo": periodo,
            "nota": nota.strip(), **comun}


def _resultado(fila):
    """Lo que la página necesita de un resultado, venga de la fuente que venga."""
    abrir = fila["abrir"]
    llamada = re.match(r'\w+\.(\w+)\("?(.+?)"?\)$', abrir)
    detalle = [fila.get(c) for c in ("de", "territorio", "frecuencia", "periodo", "unidad")]
    if fila.get("desde") and "periodo" not in fila:
        detalle.append(f"{fila['desde']} - {fila.get('hasta') or 'hoy'}")
    return {"nombre": fila["nombre"], "detalle": " · ".join(str(d) for d in detalle if d),
            "funcion": llamada[1] if llamada else "web", "id": llamada[2] if llamada else abrir}


def _citas(espacio, valor):
    """La cita de todo lo que se ha abierto o, si no hay nada, la columna 'fuente'."""
    citas = []
    for cosa in espacio.values():
        if isinstance(cosa, (ConFuente, varias.Varias)):
            citas += cosa.cita().split("\n")
        elif isinstance(cosa, datos_publicos.Agregador):
            citas += [f"{f['columna']}: {f['fuente']} ({f['unidad'] or 'sin unidad'})"
                      for f in cosa.fuentes().to_dict("records")]
    if not citas and isinstance(valor, pd.DataFrame) and "fuente" in valor.columns:
        citas = [f"Fuente: {f}." for f in valor["fuente"].dropna().unique()]
    return list(dict.fromkeys(citas))


def _nombre(datos):
    if getattr(datos, "nombre", ""):
        return datos.nombre
    if getattr(datos, "ficha", None) is not None:
        return datos.ficha["nombre"]
    if type(datos).__name__ == "Serie":
        return datos.origen()["nombre"]
    return str(datos)


def _ficheros():
    return {f.name: f.stat().st_mtime_ns for f in Path().iterdir() if f.is_file()}


def _fuente(nombre):
    return getattr(datos_publicos, FUENTES[nombre])()


FUNCIONES = {f.__name__: f for f in (ejecutar, buscar, describir, temas, de_un_tema, todas,
                                     por_temas, microdatos, ordenar, descargar)}


def atender(peticion):
    """La puerta de entrada: recibe y devuelve JSON."""
    funcion, argumentos = json.loads(peticion)
    try:
        return json.dumps({"bien": FUNCIONES[funcion](*argumentos)}, default=str)
    except Exception as error:
        return json.dumps({"mal": explicar(error)})
