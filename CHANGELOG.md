# Cambios

Lo que trae cada versión, de la más nueva a la más antigua.

## 0.17.0 (24/12/2026)

La primera versión pública.

- Licencia MIT para el código, y en el README, las condiciones de los datos de cada fuente.
- `cita()` dice también cuándo actualizó los datos la fuente, en Eurostat y en la Seguridad Social.
- La página web se puede publicar en GitHub Pages. En la publicada no van las series del Banco de España
  que son de empresas, como el euríbor: esas, desde Python.
- Banco de España: ya se abren las series de la encuesta de préstamos (`PB_...`). Si anuncia una serie y
  no pone sus datos en la web, lo dice, en vez de dar un error difícil de entender.
- El cuaderno de ejemplos usa el tipo de las hipotecas en lugar del euríbor.

## 0.16.0 (24/12/2026)

En la página web (`web/`):

- Se puede empezar por un tema, con lo que tienen todas las fuentes.
- El Ministerio de Vivienda y el SEPE tienen su pestaña.
- Un botón comprueba los datos con su fuente.
- La dirección guarda la consulta, y «Juntar datos» sigue ahí al recargar.
- La tabla oculta los códigos y lo que no cambia, y se ordena pulsando un título.
- Las secciones censales y `inundaciones.pintar()` ya funcionan con `construir.py --abrir`.

## 0.15.0 (24/12/2026)

- `SeguridadSocial`: también las bases de cotización y los cotizantes del régimen general, de los
  autónomos y de los empleados de hogar.
- Reconoce más formas de escribir una provincia: «Valencia», «Castelló», «Santa Cruz Tenerife».

## 0.14.0 (24/12/2026)

- `SeguridadSocial`: los afiliados por provincia, sexo, edad, régimen, actividad, contrato y país, mes a
  mes. También en `Temas` y en el servidor para otra IA.
- La variable `País` ya no se toma por el territorio de los datos: Granada también es un país.

## 0.13.0 (24/12/2026)

- `SEPE`: el paro registrado y los contratos de cada municipio, mes a mes desde 2006.
- Si una web contesta con solo un trozo de un fichero, avisa en vez de darlo por bueno.

## 0.12.0 (24/12/2026)

- `MinisterioVivienda`: valor tasado, alquiler por municipio, compraventas, suelo, parque, obra nueva
  y vivienda protegida. También en `Temas` y en el servidor para otra IA.

## 0.11.0 (24/12/2026)

- Página web, en `web/`, para usar la librería sin escribir código y copiar el que lo hace. Se abre
  en tu ordenador con `python web/construir.py --abrir`.

## 0.10.1 (24/12/2026)

- El cuaderno enseña `media_ponderada()` y `Estudio`.

## 0.10.0 (24/12/2026)

- Servidor para otra IA: ahora también da temas, comprueba cifras, pinta mapas y sitúa puntos.

## 0.9.0 (24/12/2026)

- `media_ponderada()`: medias de los microdatos, con su margen de error.
- `Temas`: empleo, precios, salarios y población. Ya son siete temas y 103 datos.
- `nivel()` ya no toma por provincias o comunidades los grupos de países de Eurostat, como la EFTA.

## 0.8.0 (24/12/2026)

- `Estudio`: guarda los datos con su fecha y su fuente, y dice qué ha revisado la fuente después.
- `auditar()`: ya no salen como «no encontrado» los totales que la tabla llama «Total» y la serie,
  «Total Nacional».

## 0.7.0 (24/12/2026)

- `auditar()`: comprueba cada dato contra su fuente, por un camino distinto, y enseña de dónde sale.

## 0.6.0 (24/12/2026)

- `Inundaciones`: las zonas inundables del MITECO, en un mapa, por puntos y con sus habitantes.
- `Temas`: un índice de lo que hay en todas las fuentes sobre hipotecas, vivienda y hogar.

## 0.5.0 (24/12/2026)

- `Mapas`: de los países a la sección censal, para pintar datos y situar puntos.

## 0.4.0 (24/12/2026)

- Primera versión en GitHub.
- `INE`: tablas, series y microdatos, también los antiguos.
- `Eurostat` y `BancoEspana`.
- `Agregador`: un dataset con datos de varias fuentes.
- `poner_fuente()` y `cita()`: la fuente, siempre a la vista.
- Guía para crear conectores y servidor para que otra IA use la librería.
