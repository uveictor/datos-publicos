# Crear un conector nuevo

Cómo añadir una fuente (AEMET, Catastro, OCDE...) para que se use igual que las demás.
Sirve para hacerlo a mano o para dárselo a una IA: al final hay un texto para pedírselo.

## Qué tiene que ofrecer

Quien sabe usar una fuente, sabe usar todas. Por eso los nombres no cambian.

**La fuente** (`INE`, `Eurostat`, `BancoEspana`):

| Función | Qué hace |
|---|---|
| `info()` | Guía corta: «quiero esto, uso esto», con un ejemplo que funcione |
| `buscar(frase)` | Con palabras corrientes. Devuelve `Resultados`, y `r[1]` abre el primero |
| `abrir(que)` | Reconoce un identificador o una dirección de la web |
| `tabla(id)` o `serie(id)` | Abre un conjunto de datos. Con una lista, varios |

**Cada conjunto de datos** (una tabla, una serie):

| Función | Qué hace |
|---|---|
| `info()` | Qué contiene. Si admite filtros, `info("Sexo")` da los valores posibles |
| `datos(...)` | Un DataFrame con una fila por dato |
| `nivel()` | Lo más pequeño que distingue: `{"territorio": "provincia", "tiempo": "anual"}` |
| `origen()` | Fuente, tipo, id, nombre, url y fecha de consulta |
| `cita()` | La fuente en una línea. Ya la da la clase `ConFuente` |

**Las columnas de `datos()`**:

- `fecha`: el primer día del periodo. El tercer trimestre de 2026 es `2026-07-01`.
- `periodo`: el mismo, para leerlo: `2026`, `2026T3`, `2026M11`, `2026-12-22`.
- `valor`: un número. Lo que falta va vacío, nunca un cero.
- `fuente`: de dónde sale la fila. La pone `_con_fuente()`.
- `unidad` y `serie_id`, si la fuente los da.
- Una columna por variable, y su código en otra acabada en `_codigo`.

Con esto, el dato nuevo ya funciona en `Agregador`, en los gráficos, en los mapas y en el
servidor MCP. Para que se reconozca el territorio, su nombre o su código tienen que ser los del
INE o los de Eurostat (`geo_codigo`).

## Los ficheros

```
datos_publicos/mi_fuente/
    __init__.py     una línea, para poder importarla
    api.py          las direcciones y cómo se descarga. Nada más sabe de URLs
    cliente.py      la clase MiFuente: info, buscar, abrir, tabla
    tabla.py        la clase Tabla: info, datos, nivel, origen
```

En `comun/` ya está hecho lo que sirve para todas. Mira ahí antes de programar:

| Fichero | Para qué |
|---|---|
| `http.py` | Descargar, reintentar y guardar un día lo descargado |
| `texto.py` | `Buscador`, y comparar textos sin tildes |
| `filtros.py` | Encontrar «Madrid» aunque la fuente lo llame «28 Madrid» |
| `resultados.py` | La lista numerada que devuelve `buscar()` |
| `varias.py` | `una_o_varias()`, para admitir listas |
| `tabla_local.py` | `TablaLocal`, si la fuente da la tabla entera y hay que filtrarla aquí |
| `fuente.py` | `ConFuente` y `poner_fuente()` |
| `territorio.py`, `tiempo.py` | Reconocer comunidades, provincias y frecuencias |

El ejemplo más corto para copiar es `banco_espana/`. Si la fuente tiene tablas con filtros,
`eurostat/`. Si da ficheros enteros, `ministerio_vivienda/`: solo hay que escribir `_leer()` y
`origen()`. Si no tiene API y hay que rellenar un formulario, `seguridad_social/`.

## Los pasos

1. **Mira la fuente antes de programar.** Busca su documentación oficial, pide un dato y lee
   la respuesta entera. Apunta: cómo se listan los conjuntos de datos, cómo se filtra, cómo
   escribe las fechas y los huecos, y cuál es el máximo que da de una vez.
2. **Comprueba las condiciones de uso.** Si pide una clave, va en una variable de entorno,
   nunca en el código.
3. **Escribe `api.py`** y comprueba con dos o tres peticiones que llega lo que esperas.
4. **Escribe `datos()`**, primero para un solo caso. Compara el resultado con la web.
5. **Después, `info()`, `nivel()` y `origen()`.** `ConFuente` necesita `siglas` y `origen()`.
6. **Al final, `buscar()`.** Prueba diez frases que diría alguien que no conoce la fuente. Las
   palabras que no entienda van en un `sinonimos.csv`.
7. **Guarda respuestas reales, recortadas,** en `tests/` y escribe los tests con ellas.
8. **Añade un test real** (`@pytest.mark.real`) que compare con una cifra publicada.
9. **Exporta la clase** en `datos_publicos/__init__.py`, y si lleva ficheros `.csv`,
   apúntalos en `package-data`, en `pyproject.toml`.
10. **Ponla en `FUENTES`**, en `servidor_mcp/servidor.py`, y añade un ejemplo al cuaderno y
    al `README.md`.

## Esqueleto

`api.py`:

```python
from ..comun.http import ClienteHTTP, NoEncontrado

URL = "https://..."


class ErrorMiFuente(Exception):
    """Mi fuente no puede atender la petición."""


class API:
    def __init__(self, http=None):
        self.http = http or ClienteHTTP()

    def tabla(self, id, refrescar=False, **parametros):
        try:
            return self.http.get_json(f"{URL}/{id}", parametros, refrescar)
        except NoEncontrado:
            raise ErrorMiFuente(f"No existe la tabla {id}.") from None
```

`tabla.py`:

```python
from datetime import date

import pandas as pd

from ..comun.fuente import ConFuente
from .api import URL


class Tabla(ConFuente):
    siglas = "Mi fuente"

    def __init__(self, id, nombre, api):
        self.id, self.nombre, self.api = id, nombre, api

    def datos(self, desde=None, hasta=None, ultimos=None, refrescar=False):
        respuesta = self.api.tabla(self.id, refrescar)
        df = pd.DataFrame(...)          # fecha, periodo, valor y las variables
        return self._con_fuente(df)

    def nivel(self):
        return {"territorio": "provincia", "tiempo": "anual"}

    def origen(self):
        return {"fuente": "Mi fuente (www.mifuente.es)", "tipo": "tabla", "id": self.id,
                "nombre": self.nombre, "url": f"{URL}/{self.id}",
                "consultado": date.today().isoformat()}
```

Si la fuente dice qué día actualizó los datos, `origen()` lo da también, en `"actualizado"`, y sale
en la cita.

`cliente.py`:

```python
from functools import partial

from ..comun.resultados import Resultados
from ..comun.texto import Buscador
from ..comun.varias import una_o_varias
from .api import API
from .tabla import Tabla


class MiFuente:
    def __init__(self, http=None):      # http: para que los tests no usen internet
        self._api = API(http)

    def tabla(self, id):
        return una_o_varias(id, self._abrir_tabla, "tabla")

    def buscar(self, frase, maximo=10):
        tablas = self.tablas()
        tablas["puntos"] = Buscador(tablas["nombre"]).puntuar(frase)
        tablas = tablas[tablas["puntos"] > 0].nlargest(maximo, "puntos")
        return Resultados([(t.nombre, f'fuente.tabla("{t.id}")') for t in tablas.itertuples()],
                          ["nombre", "abrir"],
                          [partial(self.tabla, id) for id in tablas["id"]],
                          "Prueba con otras palabras.")
```

## Lo que ya nos ha fallado

- **La documentación no lo dice todo.** El Banco de España anuncia un fichero `be040c` que en
  la web se llama `be04c`. Hay que probar con respuestas de verdad.
- **Las tildes.** Muchos ficheros españoles son `cp1252`, no UTF-8, y a veces mezclan los dos.
- **Las fechas.** Unas fuentes nombran el trimestre por su primer mes y otras por el último.
- **Los huecos** se escriben de mil maneras: `..`, `:`, `_`, vacío. Ninguno es un cero.
- **Los códigos no son números.** La provincia `01` no puede acabar siendo `1`.
- **Los datos se revisan.** En un test real, usa una cifra definitiva y antigua.
- **Lo que no se puede hacer, se dice.** Un error tiene que explicar qué ha pasado y qué
  opciones hay. Nunca se devuelve un dato parecido ni se rellena un hueco.

## Antes de darlo por bueno

- [ ] Una cifra comparada a mano con la web de la fuente.
- [ ] `datos()` trae `fecha`, `periodo`, `valor` y `fuente`.
- [ ] `cita()` dice quién elaboró el dato, si no fue la propia fuente.
- [ ] Un identificador, un filtro y unas fechas que no existen dan errores que ayudan.
- [ ] Funciona con una lista de identificadores y dentro de `Agregador`.
- [ ] Diez búsquedas con palabras corrientes, y el dato bueno sale entre los primeros.
- [ ] Pasan `pytest` y `pytest -m real`.
- [ ] No hay código que no se use.

## Pedírselo a una IA

> Añade a `datos_publicos` un conector de **[fuente]**. Su documentación está en
> **[dirección]**. Sigue `docs/crear_un_conector.md` paso a paso y usa `banco_espana/` como
> modelo. Antes de programar, haz peticiones reales y enséñame qué devuelve la fuente. Los
> primeros datos que necesito son **[ejemplos]**. Código sencillo, en español, comentado y sin
> nada que no se use. No lo des por terminado hasta que una cifra coincida con la web y pasen
> los tests.

## Para que se pueda auditar

Hacen falta dos métodos más en la tabla, y una línea en `FUENTES`, en `auditoria.py`:

- `enlace()`: la página donde lo ve una persona.
- `publicado(filas)`: vuelve a pedir esas filas por otra vía de la fuente, sin usar la copia
  guardada ni el código de `datos()`. Lo que devuelve está explicado en `ConFuente`.

Si la fuente no tiene otra vía no se programa, y `auditar()` lo dice.

## Y en el índice por temas

Si la fuente tiene algo sobre un tema de `datos_publicos/temas/temas.csv`, se añade una línea
por dato: `abre` es el método que lo abre e `id`, lo que se le pasa. Si la fuente es nueva, va
también en `FUENTES`, en `temas/cliente.py`.
