"""Punto de entrada al INE: buscar, ver qué hay y abrir tablas, series y encuestas."""
import re
from functools import partial
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd

from ..comun.filtros import buscar_valor, buscar_variable, en_lista, es_lista
from ..comun.resultados import Resultados
from ..comun.texto import Buscador, normalizar, palabras
from ..comun.varias import una_o_varias
from .antiguos import EncuestaAntigua, leer_catalogo
from .api import API
from .encuesta import Encuesta, elegir_nombre
from .serie import Serie
from .tabla import Tabla

CATALOGO = Path(__file__).parent / "catalogo"

# Distinguen una tabla de otra, pero no una operación: casi todas tienen provincias
TERRITORIOS = set(palabras("provincias comunidades autonomas municipios"))
ANYO = re.compile(r"\b(?:19|20)\d{2}\b")
SERIE = re.compile(r"[A-Z]\w*[A-Z]\d+$|[A-Z]\d+$")   # IPC290750
# La EPF empieza en 2006. Las encuestas de gasto anteriores están en otra página del INE
EPF, EPF_ANTERIORES = "1254736176806", "1254736176819"
MAXIMO_SERIES = 10_000   # las que da la API en una respuesta


class INE:
    def __init__(self, http=None):
        self._api = API(http)
        # Los códigos se leen como texto para no perder ceros ni confundir tipos
        self._operaciones = pd.read_csv(CATALOGO / "operaciones.csv", dtype=str).fillna("")
        self._operaciones["tablas"] = self._operaciones["tablas"].astype(int)
        self._tablas = pd.read_csv(CATALOGO / "tablas.csv", dtype=str).fillna("")
        antiguas = leer_catalogo("antiguos")
        antiguas = antiguas[["pagina", "periodo", "archivo", "url"]].drop_duplicates()
        encuestas = pd.read_csv(CATALOGO / "encuestas.csv", dtype=str)
        self._encuestas = pd.concat([
            encuestas[~encuestas["url"].isin(antiguas["url"])], antiguas]).fillna("")
        self._buscadores = None

    def info(self, operacion=None):
        """Sin nada, qué usar en cada caso. Con una operación, todo lo que hay de ella."""
        if operacion:
            return self._info_operacion(operacion)
        return pd.DataFrame([
            ("No sé dónde está el dato", "buscar", 'ine.buscar("paro por provincias")'),
            ("Quiero ver todo lo que hay de una operación", "info", 'ine.info("EPF")'),
            ("Tengo un número, un identificador o una dirección", "abrir", "ine.abrir(2852)"),
            ("Quiero un cuadro que el INE ya ha calculado", "tabla", "ine.tabla(2852)"),
            ("Quiero un solo dato a lo largo del tiempo", "serie", 'ine.serie("IPC290750")'),
            ("Quiero buscar series por lo que miden", "series",
             'ine.series("IPC", {"Provincias": "Madrid"})'),
            ("Quiero lo que contestó cada hogar o persona", "encuesta",
             'ine.encuesta("EPF", 2025, "hogar")'),
            ("Quiero varias tablas, series o años juntos", "una lista",
             'ine.encuesta("EPF", [2024, 2025], "hogar")'),
            ("Quiero ver todas las operaciones del INE", "operaciones", "ine.operaciones()"),
            ("Quiero otra función de la API del INE", "api",
             'ine.api("VARIABLES_OPERACION", "IPC")'),
        ], columns=["situacion", "usa", "ejemplo"])

    def _info_operacion(self, operacion):
        fila = self._buscar_operacion(operacion)
        codigo = fila["codigo"] or fila["nombre"]
        filas = []
        if fila["tablas"]:
            filas.append(("tablas", f"{fila['tablas']} cuadros ya calculados",
                          f'ine.tablas("{codigo}")'))
        if fila["id"]:
            filas.append(("series", "un solo dato a lo largo del tiempo",
                          f'ine.variables("{codigo}")'))
        archivos = self._archivos(fila)
        if len(archivos):
            desde, hasta = archivos["periodo"].min(), archivos["periodo"].max()
            filas.append(("microdatos", f"lo que contestó cada uno, de {desde} a {hasta}",
                          f'ine.encuestas("{codigo}")'))
        filas.append(("web", fila["nombre"], fila["enlace"]))
        return pd.DataFrame(filas, columns=["hay", "que_es", "escribe"])

    def abrir(self, que):
        """Abre una tabla o una serie sin tener que decir cuál de las dos es.

        ine.abrir(2852)                  una tabla, por su número
        ine.abrir("IPC290750")           una serie, por su identificador
        ine.abrir("https://www.ine.es/jaxiT3/Tabla.htm?t=2852")

        Tanto la tabla como la serie responden a info(), datos() y origen().
        """
        if es_lista(que):
            que = list(que)
            es_serie = [bool(SERIE.match(str(id))) for id in que]
            if any(es_serie) and not all(es_serie):
                raise ValueError("Abre por un lado las tablas y por otro las series.")
            return self.serie(que) if any(es_serie) else self.tabla(que)
        texto = str(que).strip()
        if SERIE.match(texto):
            return self.serie(texto)
        if texto.startswith("http"):
            return self.tabla(_tabla_de(texto))
        if texto.isdigit() or texto.endswith(".px"):
            return self.tabla(texto)
        raise ValueError(f"«{que}» no es un número de tabla, un identificador de serie ni una "
                         f'dirección. Prueba con ine.info("{que}") o ine.buscar("{que}").')

    def operaciones(self):
        """Todas las estadísticas del INE, estén o no en la API."""
        return self._operaciones.copy()

    def tablas(self, operacion, contiene=""):
        """Tablas de una operación: ine.tablas("IPC", contiene="provincias")"""
        fila = self._buscar_operacion(operacion)
        tablas = self._tablas[self._tablas["operacion"] == fila["id"]]
        if not fila["id"] or tablas.empty:
            raise ValueError(f"La API no lista tablas de «{fila['nombre']}». "
                             f"Búscalas en {fila['enlace'] or 'www.ine.es'} y ábrelas "
                             "con ine.tabla(número).")
        coincide = tablas["nombre"].map(normalizar).str.contains(normalizar(contiene), regex=False)
        return tablas[coincide].drop(columns="operacion").reset_index(drop=True)

    def tabla(self, id):
        """Abre una tabla por su número, o por su ruta si es de las antiguas (.px).

        El número está en la dirección de la web: Tabla.htm?t=2852 o ?tpx=33387
        Con una lista, ine.tabla([50902, 50913]), se abren juntas.
        """
        return una_o_varias(id, self._abrir_tabla, "tabla")

    def _abrir_tabla(self, id):
        nombre = self._tablas.loc[self._tablas["id"] == str(id), "nombre"]
        return Tabla(id, self._api, nombre.iloc[0] if len(nombre) else "")

    def serie(self, id):
        """Abre una serie por su identificador: ine.serie("IPC290750")

        Es la columna 'serie_id' de cualquier tabla. Se buscan con ine.series().
        Con una lista de identificadores, se abren juntas.
        """
        return una_o_varias(id, lambda uno: Serie(uno, self._api), "serie_id")

    def variables(self, operacion=None):
        """Las variables de una operación: ine.variables("IPC"). Sin nada, las de todo el INE."""
        if operacion is None:
            return _lista(self._api.pedir("VARIABLES"))
        return _lista(self._api.pedir("VARIABLES_OPERACION", self._id_operacion(operacion)))

    def valores(self, variable, operacion=None):
        """Los valores de una variable: ine.valores("Sexo", "EPA")"""
        fila = _buscar_variable(variable, self.variables(operacion))
        if operacion is None:
            return _lista(self._api.pedir("VALORES_VARIABLE", fila["id"]))
        return _lista(self._api.pedir("VALORES_VARIABLEOPERACION", fila["id"],
                                      self._id_operacion(operacion)))

    def series(self, operacion, filtros):
        """Las series de una operación que cumplen los filtros. Puede tardar medio minuto.

        s = ine.series("IPC", {"Total Nacional": "Total Nacional",
                               "Grupos ECOICOP": "Índice general",
                               "Tipo de dato": "Variación anual"})
        ine.serie(s["serie_id"]).datos()      # los datos de todas
        """
        if not filtros:
            raise ValueError("Hace falta algún filtro. Mira las variables con "
                             f'ine.variables("{operacion}").')
        variables, parametros = self.variables(operacion), {}
        for numero, (variable, elegidos) in enumerate(filtros.items(), start=1):
            variable = _buscar_variable(variable, variables)
            valores = self.valores(int(variable["id"]), operacion)
            parametros[f"g{numero}"] = [
                f"{variable['id']}:{id}" for elegido in en_lista(elegidos)
                for id in _ids_de(elegido, valores, variable["nombre"])]
        series = self._api.pedir("SERIE_METADATAOPERACION", self._id_operacion(operacion),
                                 det=2, **parametros)
        if not series:
            raise ValueError("Ninguna serie cumple esos filtros a la vez.")
        if len(series) == MAXIMO_SERIES:
            raise ValueError(f"Hay más de {MAXIMO_SERIES} series así. Añade filtros.")
        return pd.DataFrame([
            {"serie_id": s["COD"], "nombre": s["Nombre"].strip(),
             "frecuencia": s["Periodicidad"]["Nombre"], "unidad": s["Unidad"]["Nombre"],
             # Las bases antiguas del IPC, por ejemplo, están en la misma lista
             "clasificacion": (s.get("Clasificacion") or {}).get("Nombre", "")} for s in series])

    def _id_operacion(self, operacion):
        fila = self._buscar_operacion(operacion)
        if not fila["id"]:
            raise ValueError(f"La API no tiene «{fila['nombre']}». Mira su página: "
                             f"{fila['enlace']}")
        return fila["id"]

    def encuestas(self, operacion=None):
        """Sin nada, las operaciones con microdatos. Con una, lo que hay de cada periodo."""
        if operacion:
            return self._microdatos(operacion).drop(columns=["pagina", "diseno"])
        filas = []
        for pagina in self._encuestas["pagina"].unique():
            fila = self._operaciones[self._operaciones["enlace"].str.contains(pagina)].iloc[0]
            archivos = self._archivos(fila)
            filas.append({"operacion": fila["codigo"] or fila["nombre"], "nombre": fila["nombre"],
                          "desde": archivos["periodo"].min(), "hasta": archivos["periodo"].max(),
                          "archivos": len(archivos)})
        return pd.DataFrame(filas).sort_values("nombre", ignore_index=True)

    def encuesta(self, operacion, periodo, fichero=None):
        """Abre unos microdatos: ine.encuesta("EPF", 2025, "hogar")

        periodo: 2025, "2026T3" o como salga en ine.encuestas("EPF"). Con una
                 lista o range(2020, 2026), se abren juntos.
        fichero: hace falta si hay varios. Si no se da, el error dice cuáles son.
        """
        return una_o_varias(periodo, lambda uno: self._abrir_encuesta(operacion, uno, fichero),
                            "periodo")

    def _abrir_encuesta(self, operacion, periodo, fichero):
        archivos = self._microdatos(operacion)
        del_periodo = archivos[archivos["periodo"] == str(periodo)]
        if del_periodo.empty:
            raise ValueError(f"No hay microdatos de {operacion} de {periodo}. "
                             f"Hay de: {', '.join(archivos['periodo'].unique())}")
        # De los archivos antiguos ya se sabe qué ficheros traen dentro
        antiguos = leer_catalogo("antiguos")
        antiguos = antiguos[antiguos["url"].isin(del_periodo["url"])].set_index("fichero")
        actuales = del_periodo[~del_periodo["url"].isin(antiguos["url"])].set_index("archivo")
        nombres = [*antiguos.index, *actuales.index]
        nombre = nombres[0]
        if len(nombres) > 1:
            nombre = elegir_nombre(fichero, nombres, f"{operacion}, {periodo}")
        if nombre in antiguos.index:
            return EncuestaAntigua(operacion, str(periodo), antiguos.loc[nombre], self._api.http)
        return Encuesta(operacion, str(periodo), actuales.loc[nombre, "url"], self._api.http,
                        fichero, actuales.loc[nombre, "diseno"])

    def _microdatos(self, operacion):
        fila = self._buscar_operacion(operacion)
        archivos = self._archivos(fila)
        if archivos.empty:
            raise ValueError(f"No hay microdatos de «{fila['nombre']}» que se puedan leer. "
                             "Mira ine.encuestas().")
        return archivos

    def _archivos(self, fila):
        """Los archivos de microdatos que están en la página web de una operación."""
        pagina = re.search(r"cid=(\d+)", fila["enlace"])
        paginas = [pagina[1]] if pagina else []
        if EPF in paginas:
            paginas.append(EPF_ANTERIORES)
        archivos = self._encuestas[self._encuestas["pagina"].isin(paginas)]
        return archivos.sort_values(["periodo", "archivo"], ascending=[False, True],
                                    ignore_index=True)

    def api(self, funcion, *partes, **parametros):
        """Llama a cualquier función de la API y devuelve su respuesta tal cual.

        Lista de funciones: https://www.ine.es/dyngs/DAB/index.htm?cid=1100
        """
        return self._api.pedir(funcion, *partes, **parametros)

    def buscar(self, frase, maximo=10):
        """Busca tablas y operaciones con palabras corrientes.

        r = ine.buscar("paro por provincias")
        r          # la lista de resultados
        r[1]       # la tabla del resultado 1
        """
        frase = ANYO.sub(" ", frase)   # los años se piden luego, en datos()
        en_operaciones, en_tablas = self._preparar_buscadores()

        tema = " ".join(p for p in normalizar(frase).split()
                        if not TERRITORIOS.intersection(palabras(p)))
        operaciones = self._operaciones.assign(puntos=en_operaciones.puntuar(tema or frase))
        # Una tabla vale por su nombre y por la operación a la que pertenece
        puntos = dict(zip(operaciones["id"], operaciones["puntos"]))
        tablas = self._tablas.assign(
            puntos=en_tablas.puntuar(frase) + self._tablas["operacion"].map(puntos))
        # Las tablas que ya no se actualizan van detrás de las vigentes
        tablas.loc[tablas["hasta"] != "", "puntos"] *= 0.7

        # Algunas tablas se repiten para cada provincia con el mismo nombre
        tablas = tablas.sort_values("puntos", ascending=False, kind="stable")
        tablas["iguales"] = tablas.groupby(["operacion", "nombre"])["id"].transform("size")
        tablas = tablas.drop_duplicates(["operacion", "nombre"])

        operaciones = operaciones[operaciones["puntos"] > 0].nlargest(3, "puntos")
        tablas = tablas[tablas["puntos"] > 0].head(max(maximo - len(operaciones), 0))
        return self._presentar(tablas, operaciones)

    def _presentar(self, tablas, operaciones):
        nombres = self._operaciones.set_index("id")["nombre"]
        filas, abrir = [], []
        for t in tablas.itertuples():
            repetida = f" ({t.iguales} tablas con este nombre)" if t.iguales > 1 else ""
            filas.append(("tabla", t.nombre + repetida, nombres[t.operacion],
                          f"ine.tabla({t.id})"))
            abrir.append(partial(self.tabla, t.id))
        paginas = "|".join(self._encuestas["pagina"].unique())
        for o in operaciones.itertuples():
            codigo = o.codigo or o.nombre
            filas.append(("operación", o.nombre, o.tema,
                          f'ine.tablas("{codigo}")' if o.tablas else o.enlace))
            abrir.append(partial(self.tablas, codigo))
            if re.search(paginas, o.enlace):
                filas.append(("microdatos", o.nombre, o.tema, f'ine.encuestas("{codigo}")'))
                abrir.append(partial(self.encuestas, codigo))
        return Resultados(filas, ["tipo", "nombre", "de", "abrir"], abrir,
                          "Prueba con otras palabras o mira ine.operaciones().")

    def _buscar_operacion(self, texto):
        """Encuentra una operación por su código ('EPA'), su id o su nombre."""
        for columna in ("codigo", "id", "nombre"):
            iguales = self._operaciones[columna].map(normalizar) == normalizar(texto)
            if texto and iguales.any():
                return self._operaciones[iguales].iloc[0]
        # O por una parte del nombre, si solo hay una que la tenga
        contienen = self._operaciones["nombre"].map(normalizar).str.contains(
            normalizar(texto), regex=False)
        if contienen.sum() == 1:
            return self._operaciones[contienen].iloc[0]
        raise ValueError(f"No conozco la operación «{texto}». "
                         f"Prueba con ine.buscar(\"{texto}\") o mira ine.operaciones().")

    def _preparar_buscadores(self):
        """Se preparan en la primera búsqueda, no al crear el objeto."""
        if self._buscadores is None:
            sinonimos = pd.read_csv(CATALOGO / "sinonimos.csv").set_index("operacion")["palabras"]
            operaciones = self._operaciones
            extra = operaciones["codigo"].map(sinonimos).fillna(
                operaciones["nombre"].map(sinonimos)).fillna("")
            self._buscadores = (Buscador(operaciones["nombre"] + " " + extra),
                                Buscador(self._tablas["nombre"]))
        return self._buscadores


def _lista(elementos):
    """Variables o valores de la API: su número, su nombre y su código."""
    return pd.DataFrame({"id": [e["Id"] for e in elementos],
                         "nombre": [e["Nombre"].strip() for e in elementos],
                         "codigo": [e.get("Codigo") or "" for e in elementos]})


def _buscar_variable(elegida, variables):
    """La fila de una variable, por su nombre o por su id."""
    if isinstance(elegida, str):
        nombre = buscar_variable(elegida, list(variables["nombre"]))
        filas = variables[variables["nombre"] == nombre]
    else:
        filas = variables[variables["id"] == elegida]
    if len(filas) == 1:
        return filas.iloc[0]
    if filas.empty:
        raise ValueError(f"No existe la variable {elegida}. Míralas con ine.variables().")
    raise ValueError(f"Hay varias variables llamadas «{elegida}». "
                     f"Usa el id de la que quieras: {', '.join(map(str, filas['id']))}")


def _ids_de(elegido, valores, variable):
    """El id de un valor. Si el INE repite el nombre con varios ids, valen todos."""
    if isinstance(elegido, str):
        iguales = valores[valores["nombre"].map(normalizar) == normalizar(elegido)]
        if len(iguales):
            return list(iguales["id"])
    return [buscar_valor(elegido, valores, variable)["id"]]


def _tabla_de(direccion):
    """El número o la ruta de la tabla que hay en una dirección del INE."""
    if numero := re.search(r"[?&]t(?:px)?=(\d+)", direccion):
        return numero[1]
    # Tabla.htm?path=/t20/e245/p08/l0/&file=01001.px
    partes = parse_qs(urlsplit(direccion).query)
    if "path" in partes and "file" in partes:
        return f"{partes['path'][0].strip('/')}/{partes['file'][0]}"
    raise ValueError("Esa dirección no es la de una tabla del INE. Las de tablas llevan "
                     "«t=2852», «tpx=33387» o «file=01001.px».")
