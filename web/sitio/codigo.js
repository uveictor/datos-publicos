// Escribe el código Python de lo que se ha elegido en la página.
export const FUENTES = {
  ine: { nombre: "INE", clase: "INE", variable: "ine" },
  eurostat: { nombre: "Eurostat", clase: "Eurostat", variable: "eurostat" },
  bde: { nombre: "Banco de España", clase: "BancoEspana", variable: "bde" },
  vivienda: { nombre: "Ministerio de Vivienda", clase: "MinisterioVivienda", variable: "vivienda" },
  sepe: { nombre: "SEPE", clase: "SEPE", variable: "sepe" },
};

export const texto = (valor) => typeof valor === "number" ? String(valor) : JSON.stringify(valor);
const uno_o_lista = (valores) => valores.length === 1 ? texto(valores[0])
  : `[${valores.map(texto).join(", ")}]`;
// 2852 y 2020 se escriben sin comillas. "2020-03" y "0123", con ellas
const con_numeros = (valor) => /^[1-9]\d*$/.test(valor) ? Number(valor) : valor;

// ine.tabla(2852)
export function abrir({ fuente, funcion, ids }) {
  const lista = fuente === "ine" ? ids.map(con_numeros) : ids;
  return `${FUENTES[fuente].variable}.${funcion}(${uno_o_lista(lista)})`;
}

// Lo que va entre los paréntesis de datos(), una línea por argumento
function argumentos({ filtros, nivel, ultimos, desde, hasta }) {
  const partes = [];
  const { series, ...resto } = filtros;
  const elegidos = Object.entries(resto).filter(([, valores]) => valores.length);
  if (elegidos.length) {
    partes.push(`{${elegidos.map(([v, valores]) => `${texto(v)}: ${uno_o_lista(valores)}`).join(",\n     ")}}`);
  }
  if (series?.length) partes.push(`series=${uno_o_lista(series)}`);
  if (nivel) partes.push(`nivel=${texto(nivel)}`);
  if (desde) partes.push(`desde=${texto(con_numeros(desde))}`);
  if (hasta) partes.push(`hasta=${texto(con_numeros(hasta))}`);
  if (ultimos) partes.push(`ultimos=${Number(ultimos)}`);
  return partes;
}

export function datos(consulta) {
  const partes = argumentos(consulta);
  const seguido = partes.join(", ");
  if (seguido.length < 60 && !seguido.includes("\n")) return `datos(${seguido})`;
  return `datos(\n    ${partes.join(",\n    ")},\n)`;
}

const SOLO_ESPANA = 'df = df[df["geo_codigo"].str.startswith("ES")]\n';

const importar = (nombres) => `from datos_publicos import ${[...new Set(nombres)].sort().join(", ")}\n`;
const crear = (fuente) => `${FUENTES[fuente].variable} = ${FUENTES[fuente].clase}()\n`;

// Busca cada dato otra vez en su fuente y lo compara
const comprobar = (que) => `auditoria = auditar(${que})\nprint(auditoria)\nauditoria.datos()\n`;

// vista: "tabla", "grafico", "mapa" o "auditoria". resultado: lo último que se ha visto de esta consulta
export function de_consulta(consulta, vista = "tabla", resultado = null) {
  const { fuente, funcion } = consulta;
  const nombres = [FUENTES[fuente].clase];
  let final = "df\n";
  if (vista === "grafico") {
    nombres.push("poner_fuente");
    final = de_grafico(resultado?.grafico, funcion);
  } else if (vista === "auditoria") {
    nombres.push("auditar");
    final = comprobar("df");
  } else if (vista === "mapa") {
    nombres.push("Mapas");
    final = resultado?.fechas > 1
      ? 'df = df[df["fecha"] == df["fecha"].max()]   # un mapa es de una sola fecha\nMapas().pintar(df)\n'
      : "Mapas().pintar(df)\n";
  }
  return `${importar(nombres)}\n${crear(fuente)}${funcion} = ${abrir(consulta)}\n`
    + `df = ${funcion}.${datos(consulta)}\n${consulta.de_espana ? SOLO_ESPANA : ""}${final}`;
}

function de_grafico(grafico, funcion) {
  const columnas = grafico?.columnas ?? [];
  let dibujo = 'df.plot(x="fecha", y="valor")';
  if (grafico?.tipo === "barras") {
    dibujo = `df.set_index(${uno_o_lista(columnas)})["valor"].plot.barh()`;
  } else if (columnas.length) {
    dibujo = `df.pivot_table(index="fecha", columns=${uno_o_lista(columnas)}, values="valor").plot()`;
  }
  return `grafico = ${dibujo}\nponer_fuente(grafico, ${funcion})\n`;
}

export function de_dataset({ territorio, periodo, columnas }, vista = "tabla") {
  const fuentes = [...new Set(columnas.map((c) => c.consulta.fuente))];
  let codigo = importar(["Agregador", ...(vista === "auditoria" ? ["auditar"] : []), ...fuentes.map((f) => FUENTES[f].clase)]) + "\n";
  codigo += fuentes.map(crear).join("");
  codigo += `base = Agregador(territorio=${texto(territorio)}, periodo=${texto(periodo)})\n`;
  for (const { nombre, como, lugar, consulta } of columnas) {
    codigo += `\ndf = ${abrir(consulta)}.${datos(consulta)}\n`;
    if (consulta.de_espana) codigo += SOLO_ESPANA;
    codigo += `base.anadir(${texto(nombre)}, df${como ? `, como=${texto(como)}` : ""}`
      + `${lugar ? `, territorio=${texto(lugar)}` : ""})\n`;
  }
  if (vista === "auditoria") return `${codigo}\n${comprobar("base")}`;
  return `${codigo}\nbase.guardar("dataset.xlsx")   # los datos y sus fuentes\nbase.datos()\n`;
}

export function de_mapa({ nivel, europa, provincia, municipio, anyo, como }) {
  const partes = [texto(nivel)];
  if (europa && ["comunidad", "provincia"].includes(nivel)) partes.push("europa=True");
  if (municipio && ["distrito", "seccion"].includes(nivel)) partes.push(`municipio=${texto(municipio)}`);
  else if (provincia && ["municipio", "distrito", "seccion"].includes(nivel)) partes.push(`provincia=${texto(provincia)}`);
  if (anyo && ["distrito", "seccion"].includes(nivel)) partes.push(`anyo=${Number(anyo)}`);
  const codigo = `${importar(["Mapas", ...(como === "dibujo" ? ["poner_fuente"] : [])])}\nmapas = Mapas()\n`
    + `mapa = mapas.mapa(${partes.join(", ")})\nlimites = mapa.datos()\n`;
  if (como !== "dibujo") return `${codigo}limites\n`;
  const en_europa = nivel === "pais" || partes.includes("europa=True");
  return `${codigo}${en_europa ? "limites = limites.cx[-25:45, 34:72]   # sin los territorios de ultramar\n" : ""}`
    + 'grafico = limites.plot(figsize=(9, 7), color="#dbe7e4", edgecolor="#5f7f78", linewidth=0.4)\n'
    + "grafico.set_axis_off()\n"
    + "poner_fuente(grafico, mapa)\n";
}

// puntos: líneas "nombre, latitud, longitud"
export function de_puntos({ puntos, nivel, municipio }) {
  const filas = puntos.split("\n").filter((l) => l.trim()).map((linea) => {
    const partes = linea.split(",").map((p) => p.trim());
    const longitud = partes.pop(), latitud = partes.pop();
    const es_numero = (n) => /^-?\d+(\.\d+)?$/.test(n ?? "");
    if (!partes.length || !es_numero(latitud) || !es_numero(longitud)) {
      throw new Error(`Esta línea no es «nombre, latitud, longitud»: ${linea}`);
    }
    return `    (${texto(partes.join(", "))}, ${latitud}, ${longitud}),\n`;
  });
  if (!filas.length) throw new Error("Escribe al menos un punto.");
  const donde = municipio && nivel === "seccion" ? `, municipio=${texto(municipio)}` : "";
  return `import pandas as pd\n${importar(["Mapas"])}\nsitios = pd.DataFrame([\n${filas.join("")}`
    + '], columns=["sitio", "latitud", "longitud"])\n\n'
    + `mapas = Mapas()\nmapas.situar(sitios, nivel=${texto(nivel)}${donde})\n`;
}

export function de_microdatos({ operacion, periodos, fichero, columnas, etiquetas }) {
  const lista = periodos.map(con_numeros);
  const partes = [];
  const nombres = columnas.split(/[,\s]+/).filter(Boolean);
  if (nombres.length) partes.push(`[${nombres.map(texto).join(", ")}]`);
  if (etiquetas) partes.push("etiquetas=True");
  return `${importar(["INE"])}\n${crear("ine")}`
    + `encuesta = ine.encuesta(${texto(operacion)}, ${uno_o_lista(lista)}${fichero ? `, ${texto(fichero)}` : ""})\n`
    + `print(encuesta.info())   # las variables que tiene\n`
    + `df = encuesta.datos(${partes.join(", ")})\ndf\n`;
}
