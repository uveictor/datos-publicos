# Servidor MCP

Permite que otra IA busque y descargue datos con esta librería. MCP es el protocolo con el
que programas como Claude, LM Studio o Cursor usan herramientas de fuera. Si solo usas la
librería desde Python, no te hace falta.

## Ponerlo en marcha

```bash
pip install -e ".[mcp,mapas]"
```

Después, en la configuración de MCP del programa que uses, con las rutas de tu ordenador:

```json
{
  "mcpServers": {
    "datos_publicos": {
      "command": "/ruta/a/datos_publicos/.venv/bin/python",
      "args": ["/ruta/a/datos_publicos/servidor_mcp/servidor.py"]
    }
  }
}
```

Sin `mapas` funciona todo menos `mapa` y `situar`.

## Las herramientas

| Herramienta | Qué hace |
|---|---|
| `que_usar` | Qué hay en cada fuente y cómo se pide |
| `tema` | Las tablas ya elegidas de empleo, precios, salarios, población, vivienda... |
| `buscar` | Encuentra tablas y series con palabras corrientes |
| `describir` | Las variables de una tabla y los valores que admiten |
| `descargar` | Los datos, con su fuente. Como mucho 200 filas cada vez |
| `comprobar` | Si esas cifras son las que publica la fuente, buscadas por otro camino |
| `mapa` | Una imagen con cada territorio del color de su dato |
| `situar` | En qué municipio está un punto y si es zona inundable |

Un ejemplo de lo que hace la IA con «¿cuánta gente vive en Sevilla?»:

1. `buscar("ine", "población por provincias")`, que da la tabla 2852.
2. `describir("ine", "2852")`, que dice que se filtra por `Provincias` y `Sexo`.
3. `descargar("ine", "2852", {"Provincias": "Sevilla", "Sexo": "Total"}, ultimos=1)`.
4. `comprobar(...)`, con lo mismo, que dice que coincide y dónde verlo.

## Qué no hace

- No da microdatos: hay que ponderarlos, y una IA pequeña se equivoca con facilidad.
- No guarda ni cambia nada, salvo la copia local de lo descargado.

## Añadir una fuente

Basta con ponerla en `FUENTES`, en `servidor.py`, si tiene `info()`, `buscar()` y `abrir()`.
`comprobar` la acepta si está también en `auditoria.py`.
