"""Descarga las estadísticas de la Seguridad Social. Es el único sitio que conoce su dirección.

Su web (un programa llamado PxWeb) no tiene API: hay que rellenar el formulario de cada tabla,
como haría una persona, y descargar el resultado.
"""
import json
import re
from html import unescape
from urllib.parse import quote

from ..comun.http import ClienteHTTP, nueva_sesion

WEB = "https://w6.seg-social.es"
INDICES = ["/PXWeb/pxweb/es/Afiliados en alta laboral/",
           "/PXWeb/pxweb/es/Bases de cotización y cotizantes/"]
MAXIMO = 1_000_000   # cifras que da de una vez

# Los nombres que tienen en el formulario el botón del índice, las listas y el de continuar
PAGINA = "ctl00$ContentPlaceHolderMain$"
DESPLEGAR = f"{PAGINA}TableOfContent1$TableOfContent1$ActionButton"
SELECTOR = f"{PAGINA}VariableSelector1$VariableSelector1$"
LISTA = (SELECTOR + "VariableSelectorValueSelectRepeater$ctl{:02}$VariableValueSelect$"
         "VariableValueSelect$ValuesListBox")
CONTINUAR = f"{SELECTOR}ButtonViewTable"


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def tablas(self):
        """[(ruta, día en que se actualizó)] de todas las tablas.

        Una ruta acaba así: ".../Afiliados Medios/01m. Por sexo, edad y regimen.px/"
        """
        encontradas = []
        for indice in INDICES:
            def pedir(indice=indice):
                return _enviar(nueva_sesion(), indice, {DESPLEGAR: "x"}).content
            pagina = self.http.recordar(direccion(indice), pedir).decode("utf-8")
            encontradas += re.findall(r'href="(/PXWeb/pxweb/es/[^"]+\.px/)".*?'
                                      r"Actualizado: (\d+/\d+/\d+)", pagina, re.S)
        return [(unescape(ruta), dia) for ruta, dia in encontradas]

    def variables(self, ruta, refrescar=False):
        """{variable: sus valores}, en el orden del formulario. La primera es el periodo."""
        pagina = self.http.get_bytes(direccion(ruta), refrescar).decode("utf-8")
        nombres = re.findall(r'_VariableTitle">([^<]*)<', pagina)
        listas = re.findall(r'<select[^>]*ValuesListBox".*?</select>', pagina, re.S)
        return {unescape(nombre): [unescape(valor) for valor in
                                   re.findall(r"<option[^>]*>([^<]*)<", lista)]
                for nombre, lista in zip(nombres, listas)}

    def datos(self, ruta, posiciones, refrescar=False):
        """Un fichero PC-Axis con lo elegido: una lista de posiciones por variable."""
        def pedir():
            # Con sesión propia: la web recuerda en ella la última tabla que se ha pedido
            sesion = nueva_sesion()
            campos = {LISTA.format(i): elegidas for i, elegidas in enumerate(posiciones, 1)}
            vista = _enviar(sesion, ruta, {**campos, CONTINUAR: "Continuar"})
            respuesta = sesion.get(f"{vista.url.split('?')[0]}?downloadfile=FileTypePX", timeout=90)
            respuesta.raise_for_status()
            if not respuesta.content.startswith(b"CHARSET"):
                raise ValueError("La web de la Seguridad Social no ha dado los datos. Prueba más "
                                 f"tarde, o míralo en {direccion(ruta)}")
            return respuesta.content
        clave = json.dumps([ruta, posiciones])
        return self.http.recordar(clave, pedir, refrescar).decode("cp1252")


def direccion(ruta):
    return WEB + quote(ruta)


def _enviar(sesion, ruta, campos):
    """Abre la página de un formulario y lo envía relleno."""
    pagina = sesion.get(direccion(ruta), timeout=90)
    pagina.raise_for_status()
    ocultos = {}
    for campo in re.findall(r'<input[^>]*type="hidden"[^>]*>', pagina.text):
        nombre, valor = re.search(r'name="([^"]*)"', campo), re.search(r'value="([^"]*)"', campo)
        if nombre:
            ocultos[unescape(nombre[1])] = unescape(valor[1]) if valor else ""
    respuesta = sesion.post(direccion(ruta), data={**ocultos, **campos}, timeout=90)
    respuesta.raise_for_status()
    return respuesta
