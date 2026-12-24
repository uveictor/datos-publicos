# La página web

Permite usar la librería sin escribir código: empezar por un tema o buscar en una fuente, filtrar,
ver la tabla, el gráfico o el mapa, comprobar los datos con su fuente, juntar varias y descargar. Enseña
siempre el código Python que lo hace, que se puede copiar, o cambiar y ejecutar allí mismo.

## Abrirla en tu ordenador

Con la librería instalada (`pip install -e .`):

```bash
python web/construir.py --abrir
```

Se abre en `http://localhost:8000` y solo la ves tú. Tarda uno o dos minutos en prepararse.
Hace falta conexión: Python para el navegador se descarga de `cdn.jsdelivr.net`.

## Cosas útiles

- **Temas** reúne lo que tienen todas las fuentes sobre vivienda, empleo, precios...
- La tabla oculta los códigos y las columnas que dicen siempre lo mismo. Se pueden ver todas, y la
  descarga las lleva. Pulsando un título se ordena la tabla entera.
- **Comprobar con la fuente** ejecuta `auditar()`. Vale para el INE, Eurostat y el Banco de España.
- La dirección de la página guarda la consulta: sirve para volver a ella o tenerla en favoritos.
- Lo que hay en **Juntar datos** se guarda en el navegador, solo en ese ordenador. El código que
  cambies a mano no se guarda.

## Probarla

```bash
pip install -e ".[dev,mapas,pagina]"
playwright install chromium
pytest -m pagina
```

Abre la página en un navegador, sin que se vea, y pulsa sus botones con datos guardados: no pide
nada a las webs oficiales. Con `--headed` se ve lo que hace. En GitHub se repite con Firefox y con
WebKit, el motor de Safari, cada vez que cambia algo.

## Publicarla en GitHub

La publica `.github/workflows/publicar.yml` en <https://uveictor.github.io/datos-publicos/>, con cada
cambio en `main` y una vez al día, para actualizar las copias. Solo lo hace el repositorio público.

Para activarlo la primera vez: en *Settings > Pages > Source*, elige *GitHub Actions*. En una copia del
repositorio, cambia además su nombre en ese fichero.

**No van las series que son de empresas**, como el euríbor o los índices de bolsa: el Banco de España las
enseña, pero no da permiso para volver a publicarlas. Se reconocen por quien las elabora, con la lista
`EMPRESAS` de `puente.py`. Salen al buscar, y al abrirlas la página explica que hay que pedirlas desde
Python. Con `--abrir` están todas.

## Cómo funciona

Publicada, no necesita servidor. [Pyodide](https://pyodide.org) ejecuta la librería, tal cual, en el navegador.

| Fichero | Qué hace |
|---|---|
| `construir.py` | Prepara `_sitio/`: la página, la librería y las copias. Con `--abrir`, la sirve |
| `sitio/app.js` | Los paneles y el resultado |
| `sitio/codigo.js` | Escribe el código Python de lo que se elige |
| `sitio/grafico.js` | Los gráficos |
| `sitio/ejemplos.js` | Los ejemplos |
| `sitio/trabajador.js` | Arranca Python en un hilo aparte |
| `sitio/puente.py` | Adapta la librería al navegador y convierte los resultados |

## Qué no se puede hacer desde el navegador

- **Banco de España, Ministerio de Vivienda e índice de Eurostat:** no permiten que otra web los
  pida. Se usa la copia que hace `construir.py`, y la página dice de qué día es.
- **Microdatos:** el INE tampoco lo permite. La página prepara el código para tu ordenador.
- **Seguridad Social:** tampoco deja. Sale en los temas, con el código para tu ordenador.
- **Secciones y distritos censales:** el INE tampoco lo permite. En tu ordenador funcionan, porque
  se los pide `construir.py --abrir`. En la página publicada no, y tampoco
  `inundaciones.pintar()`, que los usa de fondo.
- **Proyecciones:** `to_crs()` solo admite las de la lista `PROYECCIONES` de `puente.py`.
