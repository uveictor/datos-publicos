# datos_publicos

Datos públicos en un DataFrame, sin pelearte con cada API. Siempre con su fuente.

```bash
pip install "datos-publicos[mapas] @ https://github.com/uveictor/datos-publicos/archive/refs/heads/main.zip"
```

```python
from datos_publicos import INE, poner_fuente

ine = INE()
ine.buscar("paro por provincias")           # con palabras corrientes
inflacion = ine.serie("IPC290750")
grafico = inflacion.datos(desde=2015).plot(x="fecha", y="valor")
poner_fuente(grafico, inflacion)            # y debajo, de dónde sale
```

**Sin instalar nada:** [la página web](https://uveictor.github.io/datos-publicos/) hace lo mismo en el
navegador, y enseña el código. **Con un ejemplo de cada cosa:** el cuaderno
[primeros_pasos.ipynb](ejemplos/primeros_pasos.ipynb).

![La página, con el tipo de las hipotecas desde 1990 y el código que lo descarga](docs/pagina.png)

| Fuente | Qué tiene |
|---|---|
| `INE` | España: población, empleo, precios, hogares. Tablas, series y microdatos |
| `Eurostat` | Todos los países de Europa y sus regiones, para comparar |
| `BancoEspana` | Tipos de interés y de cambio, crédito, deuda, balanza de pagos |
| `MinisterioVivienda` | Precio de la vivienda, alquiler por municipio, compraventas, suelo y obra nueva |
| `SEPE` | Paro registrado y contratos de cada municipio, mes a mes |
| `SeguridadSocial` | Afiliados por provincia, sexo, edad, régimen, actividad, contrato y país. Y sus bases de cotización |
| `Mapas` | Los límites de países, comunidades, provincias, municipios y secciones |
| `Inundaciones` | Las zonas inundables, por ríos y por mar, y quién vive en ellas |
| `Temas` | Un índice: qué tienen todas sobre empleo, precios, salarios, población, vivienda... |

## Instalar

Hace falta Python 3.10 o posterior. La línea de arriba vale en la Terminal y, con `%pip` en lugar de
`pip`, en un cuaderno. No hace falta tener git.

- Sin `[mapas]` se instala igual, pero sin geopandas ni matplotlib, que hacen falta para dibujar.
- Para tener la última versión, la misma línea con `--force-reinstall --no-deps`.
- En el `requirements.txt` de un proyecto va lo que hay entre comillas.

Para cambiarla por dentro:

```bash
git clone https://github.com/uveictor/datos-publicos
cd datos-publicos
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,mapas]"
```

## ¿Tabla, serie o encuesta?

| Quiero... | Uso | Ejemplo |
|---|---|---|
| no sé dónde está el dato | `buscar` | `ine.buscar("paro por provincias")` |
| un cuadro que el INE ya ha calculado | `tabla` | `ine.tabla(2852)` |
| una sola línea de una tabla, en el tiempo | `serie` | `ine.serie("IPC290750")` |
| lo que contestó cada hogar o persona | `encuesta` | `ine.encuesta("EPF", 2025, "hogar")` |
| abrir un número o una dirección que ya tengo | `abrir` | `ine.abrir(2852)` |

Se abra lo que se abra, después es siempre igual: `info()` dice qué contiene,
`datos()` lo descarga, `nivel()` dice hasta qué detalle llega y `cita()` da la fuente.

```python
from datos_publicos import INE

ine = INE()
ine.info()                                  # esta misma guía
ine.info("EPF")                             # todo lo que hay de una operación
```

**Varias a la vez.** Con una lista en lugar de un solo valor, se descargan juntas,
y la primera columna dice de dónde sale cada fila:

```python
ine.tabla([2852, 2853]).datos(ultimos=1)
ine.serie(["IPC290750", "IPC290754"]).datos(desde=2020)
ine.encuesta("EPF", range(2006, 2026), "hogar").datos(["GASTOT", "FACTOR"])
```

Los filtros se aplican a todas, así que las tablas tienen que tener esas variables.

## Empezar por un tema

Si lo que tienes es un tema y no una fuente, `Temas` junta lo que hay en todas:

```python
from datos_publicos import Temas

temas = Temas()
temas.info()                                # qué temas hay
r = temas.ver("hipotecas")                  # lista numerada, con lo que mide cada dato
r[11].datos(desde=2020)                     # abre el undécimo: el tipo de las hipotecas (IRPH)
```

Lo que abre es lo mismo que si lo pides a su fuente. La lista está elegida a mano y no es
todo lo que hay: para el resto, `buscar()` en cada fuente. Se amplía añadiendo una línea a
`datos_publicos/temas/temas.csv`.

## Tablas y series del INE

**Buscar.** Con palabras corrientes, sin saber cómo lo llama el INE:

```python
r = ine.buscar("paro por provincias")
r                                           # lista numerada
tabla = r[1]                                # abre el primer resultado
```

**Mirar qué hay dentro** antes de descargar:

```python
tabla = ine.tabla(2852)                     # si ya sabes el número
tabla.info()                                # sus variables
tabla.info("Provincias")                    # los valores posibles
```

**Descargar.** Los filtros van con los nombres que muestra `info()`:

```python
df = tabla.datos(
    filtros={"Provincias": ["Madrid", "Barcelona"], "Sexo": "Total"},
    desde=2010,
)
df.pivot(index="fecha", columns="Provincias", values="valor").plot()
```

El número de una tabla está en su dirección de la web del INE:
`Tabla.htm?t=2852` o `Tabla.htm?tpx=33387`. Las antiguas se abren con su ruta:
`ine.tabla("t20/e245/p08/l0/01001.px")`.

**Series.** Una serie es una sola línea de una tabla, con su identificador. Es
la columna `serie_id`, y sirve para volver a pedir justo ese dato:

```python
tabla.series({"Provincias": "Madrid"})      # sus identificadores
ine.serie("IPC290750").info()               # qué mide
ine.serie("IPC290750").datos(desde=2020)
```

También se buscan por lo que miden, sin pasar por una tabla:

```python
ine.variables("IPC")                        # las variables de una operación
ine.valores("Tipo de dato", "IPC")          # los valores de una variable
series = ine.series("IPC", {"Total Nacional": "Total Nacional",
                            "Tipo de dato": "Variación anual"})
ine.serie(series["serie_id"]).datos(ultimos=12)
```

**Ver todas las estadísticas** del INE, y las tablas de una:

```python
ine.operaciones()
ine.tablas("EPF", contiene="comunidad")
```

**Llegar al resto de la API**, tal cual la devuelve el INE:

```python
ine.api("DATOS_SERIE", "IPC290750", nult=5)
```

## Microdatos del INE

Las respuestas de cada hogar o persona encuestada. Se usan igual que una tabla:

```python
ine.encuestas()                             # cuáles hay
ine.encuestas("EPF")                        # de qué años
hogares = ine.encuesta("EPF", 2025, "hogar")
hogares.info()                              # sus variables
hogares.info("CCAA")                        # qué significa cada código
df = hogares.datos(["CCAA", "GASTOT", "FACTOR"], etiquetas=True)
```

- Los resultados se calculan **con el factor** (`FACTOR` en la EPF, `FACTOREL`
  en la EPA), que dice a cuántos hogares o personas representa cada fila.
- Lee antes la descripción en `info()`: en la EPF, `GASTOT` ya viene multiplicado
  por el factor. El gasto medio es `GASTOT.sum() / FACTOR.sum()`.
- `media_ponderada()` hace la cuenta y añade el margen de error:

  ```python
  from datos_publicos import media_ponderada

  df["gasto"] = df["GASTOT"] / df["FACTOR"]           # el de cada hogar, sin ponderar
  media_ponderada(df, "gasto", "FACTOR", por="CCAA")
  ```

  El error es aproximado y se queda algo corto, porque los microdatos no dicen cómo se eligió la
  muestra. Si el INE publica el suyo, como en la tabla 74003 para la EPF, usa ese.
- Compara tu resultado con una tabla del INE antes de usarlo. Con `Agregador` se ponen juntos,
  una columna para cada uno: hay un ejemplo en el apartado 5 del cuaderno.
- Pide solo las columnas que uses: algunos ficheros tienen millones de filas.
- La primera vez tarda, sobre todo el de gastos de la EPF (unos 200 MB). Luego
  queda guardado en `~/.cache/datos_publicos/microdatos`, que puedes borrar.
- Están los que publica el INE en su web, también los antiguos: nacimientos y
  defunciones desde 1975, la EPA desde 1999, la ECV desde 2004...
- `ine.encuestas("EPF")` incluye las encuestas de gasto anteriores a 2006: las de
  1980-1981 y 1990-1991, y la continua de 1985 a 2005. Cada una se hizo a su manera,
  así que no se pueden comparar sin más.
- Los códigos de los antiguos se han sacado de los documentos del INE con un programa.
  Si falta el significado de alguno, `datos(etiquetas=True)` deja el código. Antes de
  publicar, comprueba con `info()` y el documento del INE las variables que uses.
- No se pueden leer los hogares del censo de 1991 (el diseño está escaneado), las
  viviendas del censo de 2011 (.rar) ni parte de la ECV de 2008 a 2011 (.7z).

## Eurostat

Todas las tablas de Eurostat, de todos los países. Se usa igual, con los nombres en inglés.
Se puede buscar en español:

```python
from datos_publicos import Eurostat

eurostat = Eurostat()
eurostat.buscar("paro por edad y sexo")
tabla = eurostat.tabla("une_rt_a")
tabla.info("geo")
tabla.datos({"geo": ["Spain", "FR"], "sex": "Total"}, desde=2015)

eurostat.temas("tourism")                   # los temas, y cuántas tablas tienen
eurostat.tablas(tema="Unemployment")        # las tablas de un tema
eurostat.abrir("https://ec.europa.eu/eurostat/databrowser/view/une_rt_a/default/table")
tabla.datos({"sex": "Total"}, nivel="country", ultimos=1)         # todos los países
eurostat.tabla("demo_r_d2jan").datos(nivel="nuts2", ultimos=1)    # solo regiones
```

Todo son tablas: no tiene series sueltas, y sus microdatos no son públicos, hay que
solicitarlos a Eurostat.

## Banco de España

Todo son series, y cada una está en un cuadro:

```python
from datos_publicos import BancoEspana

bde = BancoEspana()
bde.buscar("tipo de interés de las hipotecas")
bde.serie("D_1T9H0000").datos(desde=2020)   # el IRPH
bde.temas()                                 # los temas, y cuántas series tienen
bde.series(tema="Tipos de cambio", contiene="dólar")
bde.tabla("TC_1_1").datos(ultimos=1)        # un cuadro entero, con todas sus series
```

El Banco publica también series de otros, como el INE, el BCE o Eurostat. `cita()` dice
de quién son. Algunas son de empresas, como el euríbor, y tienen [sus condiciones](#licencias).

## Ministerio de Vivienda

Siete tablas, con la vivienda por provincias y el alquiler por municipios:

```python
from datos_publicos import MinisterioVivienda

vivienda = MinisterioVivienda()
vivienda.tablas()                           # las siete, con lo que mide cada una
precios = vivienda.tabla("VDP006")          # valor tasado del metro cuadrado, desde 1995
precios.datos({"Nivel": "Provincia"}, ultimos=1)
precios.datos({"Provincia": "Madrid"}, desde=2015)
vivienda.tabla("VDP001").datos({"Municipio": "Getafe", "Dato": "Alquiler mensual"})
```

- `Nivel` separa el total nacional, las comunidades y las provincias, que vienen en la misma tabla.
- Lo que el Ministerio no publica va vacío. Por ejemplo, el precio de la vivienda protegida, o el
  número de compraventas de toda España: solo da el de cada provincia.
- El valor tasado no es el de la serie `D_USTVAME0012` del Banco de España, que hace otra media: en
  2026T2 dan 2.355 y 2.566 euros. No los mezcles.
- El alquiler sale de las declaraciones de la renta. Donde hay menos de diez viviendas alquiladas dice
  cuántas son, pero no el precio.
- Los datos no tienen una segunda vía para `auditar()`: salen como `sin comprobar`.

## SEPE

El paro registrado y los contratos de cada municipio, mes a mes desde 2006:

```python
from datos_publicos import SEPE

sepe = SEPE()
paro = sepe.tabla("paro")
paro.info()                                 # sexo, edad y sector
total = {"Sexo": "Total", "Edad": "Total", "Sector": "Total"}
paro.datos({"Municipio": "Getafe", **total}, desde=2015)
paro.datos({"Provincia": "Madrid", **total}, ultimos=1)     # todos sus municipios
sepe.tabla("contratos").datos({"Municipio": "Getafe", "Tipo de contrato": "Indefinido"})
```

- Sin fechas da solo el último año. Cada año son 9 MB, y todos, desde 2006, unos minutos.
- El SEPE cruza el sexo con la edad, o con el tipo de contrato, pero no con el sector. Para el total de
  un municipio hay que pedir `Total` en las tres variables.
- Las cifras de 1 a 4 personas no se publican: van vacías, y con `secreto` en `True`. Por eso, sumar
  municipios da algo menos que el total. El de España es la serie `D_1JA0D000` del Banco de España.
- El paro registrado cuenta a los apuntados en las oficinas. No es el de la EPA, que es una encuesta.
- Tampoco tiene una segunda vía para `auditar()`.

## Seguridad Social

Los afiliados y las bases de cotización, mes a mes, en casi cien tablas:

```python
from datos_publicos import SeguridadSocial

seguridad_social = SeguridadSocial()
seguridad_social.tablas()                   # todas, con su grupo
seguridad_social.buscar("afiliados por provincia y edad")
afiliados = seguridad_social.tabla("03m")   # por provincia, régimen y sexo, desde 2012
afiliados.info("Regímenes")
afiliados.datos({"Provincia": ["Madrid", "Sevilla"], "Sexo": "Total Sexo",
                 "Regímenes": "TODOS LOS REGÍMENES"}, desde=2020)
```

- El número dice qué cruza la tabla, y la letra, cómo cuenta: `03m` es la media del mes, que es la que
  se suele citar, y `03f`, el último día. Con una `b` detrás (`03mb`) es por comunidades. En la 10, la
  `b` quiere decir desestacionalizada.
- El cero también cuenta: `03m` son todos los afiliados y `3m`, solo los extranjeros.
- En 2026 cambió la clasificación de actividades. Las tablas acabadas en `09` llegan hasta diciembre de
  2025 y las acabadas en `25` siguen desde enero de 2026. Sus actividades no son las mismas: no las
  unas sin más.
- Las tablas traen los totales mezclados con el resto. Para una sola cifra por mes, elige un valor en
  cada variable.
- Una persona con dos trabajos puede contar dos veces: son afiliaciones, no personas.
- Las bases de cotización empiezan por `rg` (régimen general), `reta` (autónomos) u `hogar`, y siguen con
  su número: `rg05` es por provincias. Cada tabla trae la base media, en euros al mes, y los cotizantes:
  elige con `{"Tipo_registro": "Bases medias"}`.
- La base se parece al sueldo bruto, pero no lo es: tiene un mínimo y un máximo, así que se queda corta
  en los sueldos altos. En los autónomos es la que cotizan, no lo que ganan. Sale con unos meses de
  retraso, y la de los autónomos, con más de un año.
- `estado` avisa de las cifras provisionales.
- No tiene API: la librería rellena el formulario de su web. Si la cambian, puede dejar de funcionar.
- Tampoco tiene una segunda vía para `auditar()`. El total de `03f` se ha comparado con la serie
  `DEPSEGS1AF_XRTODS.M` del Banco de España y es el mismo, salvo en enero de 2012.

## La fuente, siempre

Las tablas y series traen la columna `fuente`. Para un gráfico:

```python
from datos_publicos import poner_fuente

grafico = df.plot(x="fecha", y="valor")
poner_fuente(grafico, tabla)                # la escribe debajo
tabla.cita()                                # o el texto, para ponerlo donde quieras
```

La cita dice cuándo se consultó y, si la fuente lo da, cuándo se actualizó. Lo dan Eurostat, después de
`datos()`, y la Seguridad Social.

Los microdatos no llevan la columna, porque tienen millones de filas: usa `cita()`.

## Auditar: comprobar los datos contra su fuente

`auditar()` vuelve a buscar cada dato en su fuente, por un camino distinto del que usó `datos()`, y
los compara. Vale para lo que devuelve `datos()`, también filtrado o leído de un CSV, y para un
`Agregador` entero:

```python
from datos_publicos import auditar

auditoria = auditar(df)
auditoria                                   # cuántos coinciden
auditoria.datos()                           # uno a uno, con lo publicado y dónde verlo
auditoria.camino(1)                         # un dato, paso a paso, desde quién lo publica
auditoria.guardar("auditoria.xlsx")         # todo, para adjuntarlo a un trabajo
```

| Resultado | Qué quiere decir |
|---|---|
| `coincide` | La fuente publica ahora mismo esa cifra |
| `distinto` | Publica otra: se ha cambiado aquí, o la ha revisado la fuente |
| `no encontrado` | No tiene un dato con ese nombre y esa fecha por la otra vía |
| `sin comprobar` | No hay otra vía, como en los microdatos, el SEPE, la Seguridad Social o el Ministerio de Vivienda |

- El segundo camino es, en el INE, la serie de cada dato o el CSV de su web; en Eurostat, su otra
  API, y en el Banco de España, su API en vez de sus ficheros.
- En un `Agregador` se comprueban los datos de partida y se repite la media, la suma o el último.
- Con más de 300 datos se eligen 300 al azar. Para todos, `maximo=None`.
- De las series diarias, el Banco de España solo da por su API los tres últimos años. Los
  anteriores salen como `no encontrado`.
- Se hace antes de darle la vuelta a la tabla con `pivot()`: hace falta la columna `fuente`.
- Dice si la cifra es la que publica la fuente, no si es la adecuada para lo que se estudia.

## Guardar los datos de un estudio

Las fuentes revisan sus cifras. Para que un trabajo dé los mismos números dentro de un año,
`Estudio` guarda los datos en una carpeta, con su fecha y su fuente:

```python
from datos_publicos import Estudio

estudio = Estudio("paro_2026")
estudio.guardar("paro", tabla.datos(desde=2010))    # una sola vez
paro = estudio.datos("paro")                        # siempre los mismos, y sin internet
estudio.info()                                      # qué hay, de qué día y de dónde
estudio.revisar()                                   # cuántos ha cambiado la fuente desde entonces
```

- Cada tabla es un CSV, que se abre con cualquier programa. `indice.json` lleva las fechas.
- Si con ese nombre ya hay otros datos, avisa en vez de pisarlos. Para sustituirlos, `cambiar=True`.
- Si alguien toca un CSV a mano, `datos()` avisa.
- Para un `Agregador`, guarda cada dato antes de añadirlo: así el dataset también se puede auditar.
- De los microdatos, guarda el resultado y no el fichero entero, e indica la fuente con
  `fuente=encuesta.cita()`.

## Montar un dataset con varias fuentes

`Agregador` junta los datos en una tabla, con una fila por territorio y periodo y una columna
por cada dato:

```python
from datos_publicos import Agregador

base = Agregador(territorio="comunidad", periodo="anual")
base.anadir("paro", paro.datos({"Sexo": "Ambos sexos", "Edad": "Total"}), como="media")
base.anadir("poblacion", poblacion.datos({"sex": "Total", "age": "Total"}, nivel="nuts2"))
base.datos()                                # el dataset
base.fuentes()                              # de dónde sale cada columna
base.guardar("comunidades.xlsx")            # las dos cosas, en un Excel
```

- El territorio puede ser `pais`, `comunidad`, `provincia` o `municipio`, y el periodo,
  `anual`, `trimestral` o `mensual`. `nivel()` dice hasta dónde llega cada tabla.
- Reconoce cada territorio aunque el INE y Eurostat lo escriban distinto.
- Si los datos tienen más frecuencia que el dataset, hay que decir qué hacer con ellos:
  `como="media"`, `"suma"` o `"ultimo"`. Un año incompleto se queda vacío.
- No suma provincias ni reparte datos nacionales: hace falta una tabla con ese nivel.
- Si el dato no dice de dónde es, se indica: `territorio="España"`.

## Mapas

`pintar()` reconoce de qué territorio son los datos y busca el mapa que hace falta:

```python
from datos_publicos import Mapas

mapas = Mapas()
poblacion = ine.tabla(2852).datos({"Sexo": "Total"}, ultimos=1)
mapas.pintar(poblacion, titulo="Población por provincias")
```

Sirve con lo que devuelven el INE y Eurostat, siempre que haya un solo dato por territorio.
Debajo escribe de dónde salen los datos y de dónde el mapa.

**Los límites**, en un GeoDataFrame de geopandas, para lo que quieras hacer con ellos:

```python
mapas.info()                                    # qué mapas hay
mapas.mapa("provincia").datos()
mapas.mapa("comunidad", europa=True).datos()    # las regiones de todos los países
mapas.mapa("municipio", provincia="Lugo").datos()
mapas.mapa("seccion", municipio="Lugo", anyo=2025).datos()
```

**En qué territorio está un punto**, por ejemplo una lista de colegios con sus coordenadas:

```python
mapas.situar(colegios)                          # con columnas 'latitud' y 'longitud'
mapas.situar(colegios, nivel="seccion", municipio="Lugo")
```

- Las secciones censales cambian cada año, y las hay desde 2007. La renta de un año va con
  las secciones del siguiente: para la de 2024, `anyo=2025`. Si algo no encaja, avisa.
- Los municipios son siempre los de 2026, con los límites simplificados a unos 50 metros.
- Canarias se dibuja en un recuadro, con el mismo tamaño que la península.
- Los límites de Eurostat son de EuroGeographics: hay que citarlos, como hace `cita()`, y
  solo se pueden usar gratis para fines no comerciales.

## Zonas inundables

Las del Ministerio para la Transición Ecológica (MITECO), que calcula hasta dónde llegaría una
inundación de las que se esperan cada 10, 50, 100 o 500 años:

```python
from datos_publicos import Inundaciones

inundaciones = Inundaciones()
inundaciones.pintar("Paiporta")                     # el mapa del municipio
inundaciones.pintar("Cádiz", origen="mar")
inundaciones.zonas("Paiporta", 100).datos()         # los límites, para geopandas
inundaciones.situar(viviendas)                      # si cada punto está en zona inundable
inundaciones.poblacion(100)                         # habitantes afectados por municipio
```

`poblacion()` se puede pintar con `mapas.pintar()`.

- «Cada 100 años» es una media: cada año hay una probabilidad del 1 %.
- Solo están los tramos de río y de costa estudiados. Que un sitio no salga en el mapa **no
  quiere decir que no se inunde**, y una inundación real puede llegar más lejos.
- Los límites de `zonas()` llegan algo simplificados: unos pocos metros en un municipio normal
  y hasta unos 20 en los más grandes.
- Sirve para estudiar, no para trámites.

## Conviene saber

- Todas las tablas traen `fecha`, `periodo`, `valor` y `fuente`.
- `fecha` es el primer día del periodo: la del tercer trimestre es el 1 de julio.
- En el INE, `valor` va en la unidad y la escala que indican sus columnas: 5 con escala
  «Miles» son 5.000.
- `estado`, en el INE y Eurostat, dice si el dato es definitivo, provisional o un avance.
- `secreto` marca los valores ocultos por secreto estadístico.
- Algunas tablas no tienen fechas: la columna `fecha` sale vacía.
- Lo descargado se guarda un día en `~/.cache/datos_publicos`. Para pedirlo de
  nuevo, usa `datos(refrescar=True)`.
- El INE envía despacio las tablas grandes. Bajar entera la del IPC por
  comunidades lleva unos minutos; con `filtros`, `desde` o `ultimos`, segundos.
- Si una tabla es demasiado grande, el INE no la da entera y hay que filtrarla.
- `tabla.origen()` da la fuente, la dirección y el día de la consulta, por separado.

## Usarla desde una página web

[La página](https://uveictor.github.io/datos-publicos/) sirve para elegir un tema, filtrar, ver,
comprobar y descargar los datos sin escribir código, y además enseña el código para copiarlo. Los datos
que un navegador no puede pedir se copian cada día.

En tu ordenador hace alguna cosa más, como las secciones censales y el euríbor:

```bash
python web/construir.py --abrir
```

Cómo funciona: [web/README.md](web/README.md).

## Licencias

**El código** es libre, con la licencia [MIT](LICENSE): se puede usar, cambiar y vender, sin garantía.

**Los datos** son de cada fuente, y al usarlos aceptas sus condiciones. Todas piden que se la nombre, que
es lo que hace `cita()`, y que no se cambien las cifras ni parezca que apoya tu trabajo:

| Fuente | Condiciones | ¿Uso comercial? |
|---|---|---|
| INE | [CC BY 4.0](https://ine.es/dyngs/AYU/es/index.htm?cid=125). Los microdatos, con una cita propia, que está en el mismo aviso | Sí |
| Eurostat | [Las suyas](https://ec.europa.eu/eurostat/help/copyright-notice), con alguna excepción que está ahí | Sí |
| Límites de países, regiones y provincias | De © EuroGeographics, que hay que nombrar ([condiciones](https://ec.europa.eu/eurostat/web/gisco/geodata/statistical-units)) | **No** |
| Banco de España | [Las suyas](https://www.bde.es/wbe/es/estadisticas/recursos/terminos/terminos-de-uso.html). No incluyen las series que son de otros | Sí, avisando de que en bde.es son gratis |
| Euríbor | Es de [EMMI](https://www.emmi-benchmarks.eu), aunque lo dé el Banco de España | Con su licencia |
| Ministerio de Vivienda | [Las suyas](https://www.mivau.gob.es/ministerio/aviso-legal): citar «Origen de los datos: Ministerio de Vivienda y Agenda Urbana» | Sí |
| SEPE | [CC BY 4.0](https://datos.gob.es/es/catalogo/ea0041513-paro-registrado-por-municipio) | Sí |
| Seguridad Social | [Las suyas](https://www.seg-social.es/wps/portal/wss/internet/InformacionUtil/596) | Sí |
| MITECO | CC BY 4.0 | Sí |

Si con los datos haces una cuenta, el resultado es tuyo: «Elaboración propia con datos de...». Esto es un
resumen y no un consejo legal: antes de publicar o vender algo, lee las condiciones de la fuente.

Este proyecto no tiene relación con ninguna de ellas.

## Mantener

```bash
pytest                                      # rápido, sin internet
pytest -m real                              # contra las fuentes de verdad
pytest -m pagina                            # la página web, en un navegador (web/README.md)
python -m datos_publicos.ine.actualizar_catalogo   # operaciones, tablas y encuestas nuevas
```

GitHub pasa las rápidas en cada cambio, y las que llaman a las fuentes, cada lunes. Si una fuente
deja de responder como antes, se abre una issue sola.

**¿Algo no funciona o falta una fuente?** Cuéntalo en las
[issues](https://github.com/uveictor/datos-publicos/issues). Lo que trae cada versión está en
[CHANGELOG.md](CHANGELOG.md).

Los microdatos en formato antiguo están en los tres `.csv.gz` del catálogo, que no se
actualizan solos.

Si `buscar()` no entiende una palabra, añádela en
`datos_publicos/ine/catalogo/sinonimos.csv`, `datos_publicos/eurostat/traducciones.csv` o
`datos_publicos/banco_espana/sinonimos.csv`.

- Para añadir otra fuente: [docs/crear_un_conector.md](docs/crear_un_conector.md).
- Para que otra IA use la librería: [servidor_mcp/README.md](servidor_mcp/README.md).
