"""Vuelve a descargar la lista de operaciones y tablas del INE.

    python -m datos_publicos.ine.actualizar_catalogo

Ninguna lista del INE está completa, así que se juntan cuatro: la API, la web,
la página de microdatos y la de estadísticas experimentales.
También apunta la dirección de cada fichero de microdatos.
Tarda unos diez minutos y necesita beautifulsoup4.
"""
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile

import pandas as pd
import requests
from bs4 import BeautifulSoup

from ..comun.http import ClienteHTTP
from ..comun.texto import normalizar
from ..comun.zip_remoto import abrir_zip
from .api import API
from .encuesta import ES_DISENO, ficheros_de_datos

CARPETA = Path(__file__).parent / "catalogo"
WEB = "https://www.ine.es"
COLUMNAS = ["codigo", "id", "nombre", "tema", "activa", "ultimo_dato",
            "tablas", "microdatos", "enlace"]

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def actualizar():
    api = API()
    operaciones = api.pedir("OPERACIONES_DISPONIBLES", refrescar=True)
    tablas = leer_tablas(api, operaciones)
    web, experimentales, microdatos = leer_web(), leer_experimentales(), leer_microdatos()

    filas = []
    for operacion in operaciones:
        enlace = operacion.get("Url") or ""
        pagina = web.get(_cid(enlace)) or _por_nombre(web, operacion["Nombre"]) or {}
        experimental = "/experimental/" in enlace or operacion["Codigo"] in experimentales
        filas.append({
            **pagina,
            "codigo": operacion["Codigo"], "id": operacion["Id"],
            "nombre": operacion["Nombre"].strip(),
            "tema": "Experimentales" if experimental else pagina.get("tema", ""),
            "tablas": int((tablas["operacion"] == operacion["Id"]).sum()),
            "enlace": pagina.get("enlace") or (WEB + enlace if enlace.startswith("/") else enlace),
        })

    # Lo que está en la web pero no en la API
    ya_estan = {fila["enlace"].split("#")[0] for fila in filas}
    codigos = {operacion["Codigo"] for operacion in operaciones}
    filas += [pagina for pagina in web.values() if pagina["enlace"] not in ya_estan]
    filas += [{"nombre": nombre, "tema": "Experimentales", "enlace": enlace}
              for codigo, (nombre, enlace) in experimentales.items()
              if codigo not in codigos and enlace not in ya_estan]

    for fila in filas:
        fila["microdatos"] = microdatos.get(_cid(fila["enlace"]), "")

    catalogo = pd.DataFrame(filas)[COLUMNAS].sort_values(["tema", "nombre"])
    catalogo["id"] = catalogo["id"].astype("Int64")
    catalogo["tablas"] = catalogo["tablas"].fillna(0).astype(int)
    CARPETA.mkdir(exist_ok=True)
    catalogo.to_csv(CARPETA / "operaciones.csv", index=False)
    tablas.to_csv(CARPETA / "tablas.csv", index=False)
    encuestas = leer_encuestas()
    encuestas.to_csv(CARPETA / "encuestas.csv", index=False)
    print(f"{len(catalogo)} operaciones, {len(tablas)} tablas y "
          f"{len(encuestas)} archivos de microdatos")


def leer_tablas(api, operaciones):
    """Todas las tablas que la API sabe listar, con la operación a la que pertenecen."""
    def pedir(operacion):
        tablas = api.pedir("TABLAS_OPERACION", operacion["Id"], tip="A", refrescar=True)
        return [{"id": t["Id"], "nombre": t["Nombre"].strip(), "operacion": operacion["Id"],
                 "frecuencia": t.get("T3_Periodicidad"), "desde": t.get("Anyo_Periodo_ini"),
                 # Solo las tablas que ya no se actualizan tienen año final
                 "hasta": t.get("Anyo_Periodo_fin")} for t in tablas]

    with ThreadPoolExecutor(5) as hilos:
        return pd.DataFrame([t for tablas in hilos.map(pedir, operaciones) for t in tablas])


def leer_web():
    """Lista de operaciones de INEbase: {número de página: datos}"""
    operaciones = {}
    for enlace in _enlaces("/dyngs/INEbase/listaoperaciones.htm", "INEbase/operacion.htm"):
        tabla = enlace.find_parent("table")
        if not tabla:
            continue
        cid = _cid(enlace["href"])
        periodica = "sin periodicidad" not in _texto(tabla.find("th"))
        operaciones.setdefault(cid, {
            "nombre": _texto(enlace),
            "tema": _texto(tabla.find_previous("span", class_="title")),
            "activa": "sí" if periodica else "no periódica o finalizada",
            "ultimo_dato": _texto(enlace.find_parent("tr").find("td")),
            "enlace": f"{WEB}/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid={cid}"})
    return operaciones


def leer_microdatos():
    """{número de página: años disponibles}"""
    anyos = {}
    for enlace in _enlaces("/dyngs/SER/index.htm?cid=1388", "operacion.htm"):
        fila = enlace.find_parent("tr")
        if fila:
            # Si hay módulos especiales, van después: vale la primera fila
            anyos.setdefault(_cid(enlace["href"]), _texto(fila.find_all("td")[-1]))
    return anyos


def leer_encuestas():
    """Los ZIP de microdatos, con su periodo y su diseño de registro."""
    paginas = {}
    for enlace in _enlaces("/dyngs/SER/index.htm?cid=1388", "operacion.htm"):
        direccion = requests.compat.urljoin(WEB, enlace["href"].split("#")[0])
        paginas.setdefault(_cid(direccion), direccion.replace("INEbase/op", "INEbase/es/op"))

    http = ClienteHTTP()
    with ThreadPoolExecutor(12) as hilos:
        filas = [f for pagina in hilos.map(_leer_pagina, paginas.items()) for f in pagina]
        # Los más antiguos están en formatos que la librería no lee
        sirven = list(hilos.map(lambda fila: _es_estandar(fila["url"], http), filas))
    encuestas = pd.DataFrame(filas)[sirven]
    return encuestas.drop_duplicates("url").sort_values(
        ["pagina", "periodo", "archivo"], ascending=[True, False, True])


def _leer_pagina(pagina):
    """Los archivos se eligen en desplegables o en enlaces, cada uno tras su diseño."""
    cid, direccion = pagina
    filas, disenos = [], []
    for elemento in _leer_html(direccion).find_all(["option", "a"]):
        ruta = elemento.get("value") or elemento.get("href") or ""
        archivo = PurePosixPath(ruta)
        if "/microdatos/" not in ruta or archivo.suffix not in (".zip", ".xlsx"):
            continue
        url = requests.compat.urljoin(WEB, ruta)
        if ES_DISENO.search(archivo.name):
            disenos.append(url)
        elif archivo.suffix == ".zip":
            periodo = _periodo(_texto(elemento), ruta, disenos)
            del_periodo = [d for d in disenos if periodo in d]
            filas.append({"pagina": cid, "periodo": periodo, "archivo": archivo.stem, "url": url,
                          "diseno": (del_periodo or disenos or [""])[-1]})
    for fila in filas:
        # 'dr_MNPmatrim_Desde2025.xlsx' no sirve para años anteriores
        desde = re.search(r"Desde(\d{4})", fila["diseno"])
        if desde and desde[1] > fila["periodo"]:
            fila["diseno"] = next((d for d in reversed(disenos)
                                   if "Desde" in d and d != fila["diseno"]), "")
    return filas


def _periodo(texto, ruta, disenos):
    """'Trimestre 3/2026' -> '2026T3', 'Enero2026' -> '2026M01', '2025' -> '2025'"""
    if trimestre := re.search(r"trimestre (\d)/(\d{4})", texto, re.IGNORECASE):
        return f"{trimestre[2]}T{trimestre[1]}"
    mes = re.match(r"([a-z]+)\s*(\d{4})$", normalizar(texto))
    if mes and mes[1] in MESES:
        return f"{mes[2]}M{MESES.index(mes[1]) + 1:02}"
    # datos_2425.zip y datos_23_2024.zip son dos años; datos_2021.zip, uno
    if dos_anyos := re.search(r"_((?!19|20)\d\d|\d\d_20)(\d\d)\.zip$", ruta):
        return f"20{dos_anyos[1][:2]}-20{dos_anyos[2]}"
    # Si no está en el texto ni en la ruta, estará en el diseño
    for lugar in (texto, ruta, *disenos[-1:]):
        if anyo := re.search(r"(?:19|20)\d\d(?:-(?:19|20)\d\d)?(?!\d)", lugar):
            return anyo[0]
    anyo = ruta[-6:-4]   # datos_epsh12.zip
    return f"19{anyo}" if anyo > "50" else f"20{anyo}"


def _es_estandar(url, http):
    """True si trae los datos en la carpeta CSV, directamente o en un ZIP interior."""
    try:
        with abrir_zip(url, http.sesion) as zip:
            for miembro in ficheros_de_datos(zip).values():
                if not miembro.lower().endswith(".zip"):
                    return True
                # El nombre del primer fichero de un ZIP empieza en el byte 30
                with zip.open(miembro) as interior:
                    return interior.read(33)[30:] == b"CSV"
    except (requests.RequestException, BadZipFile):
        print("No se puede abrir", url)
    return False


def leer_experimentales():
    """{código, o enlace si no tiene: (nombre, enlace)}"""
    operaciones = {}
    for enlace in _enlaces("/experimental/experimental.htm", "/experimental_"):
        nombre = _texto(enlace)
        if nombre == "English":
            continue
        direccion = requests.compat.urljoin(f"{WEB}/experimental/", enlace["href"])
        codigo = re.search(r"\(([A-Z]+)\)", nombre)
        operaciones[codigo[1] if codigo else direccion] = (nombre, direccion)
    return operaciones


def _enlaces(pagina, contiene):
    html = _leer_html(WEB + pagina)
    return [a for a in html.find_all("a", href=True) if contiene in a["href"]]


def _leer_html(url):
    respuesta = requests.get(url, timeout=90)
    respuesta.raise_for_status()
    return BeautifulSoup(respuesta.content, "html.parser")


def _por_nombre(web, nombre):
    for pagina in web.values():
        if normalizar(pagina["nombre"]) == normalizar(nombre):
            return pagina


def _cid(enlace):
    numero = re.search(r"cid=(\d+)", enlace)
    return numero[1] if numero else None


def _texto(elemento):
    return elemento.get_text(" ", strip=True) if elemento else ""


if __name__ == "__main__":
    actualizar()
