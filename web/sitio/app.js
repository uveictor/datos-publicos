import * as codigo from "./codigo.js";
import { DATASET, EJEMPLOS } from "./ejemplos.js";
import { dibujar } from "./grafico.js";
import { h, sin_tildes } from "./util.js";

const $ = (id) => document.getElementById(id);
const MAXIMO_VALORES = 150;   // casillas que se enseñan de una vez
const FRASES = {
  ine: ["paro por provincias", "Población, empleo, precios, hogares… de España, hasta el municipio."],
  eurostat: ["paro por edad y sexo", "Todos los países de Europa y sus regiones. Los nombres están en inglés, pero puedes buscar en español."],
  bde: ["tipo de interés de las hipotecas", "Tipos de interés y de cambio, crédito, deuda y balanza de pagos."],
  vivienda: ["", "Precios, alquiler, compraventas, suelo y obra nueva."],
  sepe: ["", "El paro registrado y los contratos de cada municipio, mes a mes desde 2006. Cada año son 9 MB: con pocos periodos va más rápido."],
};
const IDENTIFICADOR = /^(\d+|https?:\S+|\S+\.px|[A-Z][A-Z_]*\d[\w.]*|D\w+\.\w|[a-z]+\w*_\w+)$/;

// --- Python, en su hilo ---

let trabajador, pendientes, ocupado = 0, numero_peticion = 0;

function arrancar() {
  pendientes = new Map();
  ocupado = 0;
  trabajador = new Worker("trabajador.js", { type: "module" });
  poner_estado("Preparando", true);
  trabajador.onmessage = ({ data }) => {
    if (data.estado) poner_estado(data.estado, true);
    if (data.preparado && !ocupado) poner_estado("Listo");
    if (data.roto) no_arranca(data.roto);
    if (data.roto_al_ejecutar) {
      const esperando = [...pendientes.values()];
      trabajador.terminate();
      arrancar();
      esperando.forEach((resolver) => resolver({ mal: "Este código ha parado Python en el navegador, y se está volviendo a preparar. Puede que pida demasiados datos: prueba con menos o ejecútalo en tu ordenador." }));
    } else if (data.id) {
      pendientes.get(data.id)?.(data.respuesta);
      pendientes.delete(data.id);
    }
  };
  trabajador.onerror = (evento) => no_arranca(evento.message || "");
}

function no_arranca(detalle) {
  poner_estado("No se ha podido preparar Python");
  mostrar_mal(`No se ha podido preparar Python en el navegador. Comprueba la conexión y vuelve a cargar la página. ${detalle.slice(0, 300)}`);
}

function poner_estado(texto, girando = false) {
  $("estado").textContent = texto + (girando ? "…" : "");
  $("estado").classList.toggle("ocupado", girando);
}

async function pedir(funcion, ...argumentos) {
  const id = ++numero_peticion;
  ocupado++;
  const respuesta = await new Promise((resolver) => {
    pendientes.set(id, resolver);
    trabajador.postMessage({ id, funcion, argumentos });
  });
  if (respuesta.cancelada) throw new Cancelada();
  ocupado = Math.max(0, ocupado - 1);
  if (ocupado === 0 && !$("estado").textContent.startsWith("Preparando")) poner_estado("Listo");
  if (respuesta.mal) throw new Error(respuesta.mal);
  return respuesta.bien;
}

class Cancelada extends Error {}

// Una descarga a medias solo se puede parar cerrando el hilo y abriendo otro
function cancelar() {
  const esperando = [...pendientes.values()];
  trabajador.terminate();
  arrancar();
  esperando.forEach((resolver) => resolver({ cancelada: true }));
  vaciar();
}

// --- lo que se ha elegido ---

const POCAS_TABLAS = ["vivienda", "sepe"];   // no hace falta buscar: se enseñan todas
const DE_COPIA = { eurostat: "La lista de tablas es una copia", bde: "Los datos son una copia", vivienda: "Los datos son una copia" };
const nueva = (fuente) => ({ fuente, frase: "", lista: null, titulo_lista: "", abierta: null, consulta: null, desde_temas: false });
const estado = {
  pestana: "temas",
  temas: { lista: null, elegido: "" },
  fuentes: Object.fromEntries(Object.keys(codigo.FUENTES).map((fuente) => [fuente, nueva(fuente)])),
  dataset: { territorio: "comunidad", periodo: "anual", columnas: [] },
  mapa: { que: "limites", nivel: "provincia", provincia: "", municipio: "", anyo: "", europa: false, como: "dibujo",
    puntos: "Puerta del Sol, 40.4169, -3.7035\nCatedral de Sevilla, 37.3858, -5.9931\nCatedral de Santiago, 42.8806, -8.5446",
    situar_en: "municipio" },
  micro: { operacion: "", operaciones: null, archivos: null, periodos: [], fichero: "", columnas: "", etiquetas: true },
  ejemplo: EJEMPLOS[0][1][0][1],
};
// Lo que se ve a la derecha. 'tabla' se guarda para volver a ella después de ver el mapa
let vista = "tabla", tabla = null, todas_las_columnas = false, generado = "", ejecutando = false, ultima_ejecucion = 0;

const PESTANAS = {
  temas: ["Temas", panel_temas],
  ine: ["INE", () => panel_fuente("ine")],
  eurostat: ["Eurostat", () => panel_fuente("eurostat")],
  bde: ["Banco de España", () => panel_fuente("bde")],
  vivienda: ["Vivienda", () => panel_fuente("vivienda")],
  sepe: ["SEPE", () => panel_fuente("sepe")],
  micro: ["Microdatos", panel_micro],
  dataset: ["Juntar datos", panel_dataset],
  mapa: ["Mapas", panel_mapa],
  ejemplos: ["Más ejemplos", panel_ejemplos],
};
const consulta_actual = () => estado.fuentes[estado.pestana]?.consulta;

function ir_a(pestana) {
  estado.pestana = pestana;
  vista = "tabla";
  tabla = null;
  ejecutando = false;
  $("pestanas").replaceChildren(...Object.entries(PESTANAS).map(([clave, [nombre]]) =>
    h("button", { type: "button", "aria-current": clave === pestana ? "page" : null, onclick: () => ir_a(clave) }, nombre)));
  pintar_panel();
  vaciar();
  escribir_codigo();
}

function pintar_panel() {
  $("panel").replaceChildren(...[PESTANAS[estado.pestana][1]()].flat().filter(Boolean));
}

// Hay cosas que tardan: al volver, puede que ya se esté mirando otra pestaña
async function en_panel(boton, hacer) {
  const pestana = estado.pestana;
  if (boton) boton.disabled = true;
  try {
    await hacer();
    if (estado.pestana === pestana) pintar_panel();
  } catch (error) {
    if (!(error instanceof Cancelada) && estado.pestana === pestana) mostrar_mal(error.message);
  }
  if (boton) boton.disabled = false;
}

// --- temas ---

function panel_temas() {
  const t = estado.temas;
  if (!t.lista) en_panel(null, async () => { t.lista = await pedir("por_temas"); });
  const datos = t.lista && Object.hasOwn(t.lista, t.elegido) && t.lista[t.elegido];
  return [
    h("h2", {}, "¿Qué quieres estudiar?"),
    h("p", { class: "ayuda" }, "Lo que tienen todas las fuentes sobre un tema. Está elegido a mano: para el resto, busca en cada fuente."),
    t.lista ? h("div", { class: "temas" }, Object.entries(t.lista).map(([tema, suyos]) =>
      h("button", { type: "button", class: "boton", "aria-pressed": String(tema === t.elegido), onclick: () => { t.elegido = tema; pintar_panel(); escribir_direccion(); } },
        tema === "poblacion" ? "Población" : tema[0].toUpperCase() + tema.slice(1), " ", h("small", {}, suyos.length))))
      : h("p", { class: "ayuda" }, "Cargando los temas…"),
    datos && lista_de({ lista: datos, titulo_lista: `${datos.length} datos` }),
  ];
}

// Se abre en la pestaña de su fuente, y de allí se puede volver
function abrir_de_tema(resultado) {
  const { fuente, funcion, id } = resultado;
  if (fuente === "inundaciones") {
    estado.ejemplo = `from datos_publicos import Inundaciones\n\nInundaciones().${funcion}(${Number(id)})\n`;
    ir_a("ejemplos");
    ejecutar();
    return;
  }
  if (fuente === "seguridad_social") {
    estado.ejemplo = `from datos_publicos import SeguridadSocial\n\nSeguridadSocial().${funcion}(${codigo.texto(id)}).datos(ultimos=1)\n`;
    ir_a("ejemplos");
    ejecutar();   // dice que hay que llevarse el código
    return;
  }
  const f = estado.fuentes[fuente];
  if (funcion === "encuestas") return pulsar(f, resultado);
  f.abierta = f.consulta = null;
  f.desde_temas = true;
  ir_a(fuente);
  pulsar(f, resultado);
}

// --- panel de una fuente ---

function panel_fuente(fuente) {
  const f = estado.fuentes[fuente];
  if (f.abierta) return panel_consulta(f);
  const [ejemplo, ayuda] = FRASES[fuente];
  const de_temas = f.desde_temas && h("button", { type: "button", class: "enlace", style: "justify-self:start", onclick: () => { f.desde_temas = false; ir_a("temas"); } }, "Volver a los temas");
  if (POCAS_TABLAS.includes(fuente)) {
    if (!f.lista) en_panel(null, async () => {
      f.lista = await pedir("todas", fuente);
      f.titulo_lista = "Todas sus tablas";
    });
    return [de_temas, h("h2", {}, codigo.FUENTES[fuente].nombre), h("p", { class: "ayuda" }, ayuda), f.lista && lista_de(f), aviso_copia(fuente)];
  }
  const caja = h("input", { type: "search", value: f.frase, placeholder: ejemplo, "aria-label": "Qué buscas" });
  const boton = h("button", { class: "principal" }, "Buscar");
  return [
    de_temas,
    h("h2", {}, "Busca un dato"),
    h("p", { class: "ayuda" }, ayuda),
    h("form", { class: "fila buscador", onsubmit: (evento) => {
      evento.preventDefault();
      f.frase = caja.value.trim() || ejemplo;
      const partes = f.frase.split(/[,\s]+/).filter(Boolean);
      if (partes.every((p) => IDENTIFICADOR.test(p))) en_panel(boton, () => abrir(f, partes));
      else en_panel(boton, async () => {
        f.lista = await pedir("buscar", fuente, f.frase);
        f.titulo_lista = f.lista.length ? `Resultados de «${f.frase}»` : `Nada con «${f.frase}». Prueba con otras palabras.`;
      });
    } }, caja, boton),
    h("p", { class: "ayuda" }, "También puedes escribir un identificador, varios o la dirección de una tabla. ",
      h("button", { type: "button", class: "enlace", onclick: (e) => en_panel(e.target, async () => {
        const temas = await pedir("temas", fuente);
        f.lista = temas.map(([id, nombre, n]) => ({ nombre, detalle: `${n} ${fuente === "bde" ? "series" : "tablas"}`, funcion: "tema", id }));
        f.titulo_lista = `${temas.length} ${fuente === "ine" ? "operaciones" : "temas"}`;
      }) }, fuente === "ine" ? "Ver todas las operaciones" : "Ver todos los temas")),
    f.lista && lista_de(f),
    aviso_copia(fuente),
  ];
}

const aviso_copia = (fuente) => fecha_copia && DE_COPIA[fuente] && h("p", { class: "ayuda" }, `${DE_COPIA[fuente]} del ${fecha_copia}.`);

function lista_de(f) {
  const ul = h("ul", { class: "lista" });
  const poner = (texto = "") => {
    const buscado = sin_tildes(texto);
    const elegidos = f.lista.filter((r) => sin_tildes(`${r.nombre} ${r.id}`).includes(buscado));
    ul.replaceChildren(...elegidos.slice(0, 300).map((r) => h("li", {}, h("button", { type: "button", onclick: (e) => (f.fuente ? pulsar(f, r, e.currentTarget) : abrir_de_tema(r)) },
      h("span", {}, r.nombre), h("small", {}, r.detalle, ["tabla", "serie"].includes(r.funcion) ? [r.detalle ? " · " : "", h("code", {}, r.id)] : ""),
      ACCIONES[r.funcion] && h("small", {}, ACCIONES[r.funcion])))));
    if (elegidos.length > 300) ul.append(h("li", { class: "nota" }, `Hay ${elegidos.length}. Escribe algo para reducirlas.`));
  };
  poner();
  return h("div", { class: "variables" }, h("h3", {}, f.titulo_lista),
    f.lista.length > 25 && h("input", { type: "search", placeholder: "Filtrar esta lista", "aria-label": "Filtrar esta lista", oninput: (e) => poner(e.target.value) }),
    ul);
}
const ACCIONES = { tablas: "Ver sus tablas", encuestas: "Ver sus microdatos", web: "No está en la API. Abrir su página web" };

function pulsar(f, resultado, boton) {
  const { funcion, id, nombre } = resultado;
  if (funcion === "web") {
    if (/^https?:/.test(id)) window.open(id, "_blank", "noopener");
  } else if (funcion === "encuestas") {
    ir_a("micro");
    elegir_operacion(id);
  } else if (funcion === "tablas" || funcion === "tema") {
    en_panel(boton, async () => {
      f.lista = await pedir("de_un_tema", f.fuente, id);
      f.titulo_lista = nombre;
    });
  } else {
    en_panel(boton, () => abrir(f, [id]));
  }
}

async function abrir(f, ids, guardada = {}) {
  const abierta = await pedir("describir", f.fuente, ids);
  f.abierta = abierta;
  f.consulta = { fuente: f.fuente, funcion: abierta.funcion, ids: abierta.ids, filtros: {}, nivel: "", de_espana: false,
    ultimos: abierta.funcion === "serie" ? "" : f.fuente === "sepe" ? "3" : "10", desde: "", hasta: "", ...guardada };
  if (estado.fuentes[estado.pestana] !== f) return;
  tabla = null;
  vaciar();
  escribir_codigo();
}

function panel_consulta(f) {
  const { abierta, consulta } = f;
  const cambiar = (clave) => (e) => { consulta[clave] = e.target.value.trim(); ha_cambiado(); };
  return [
    h("button", { type: "button", class: "enlace", style: "justify-self:start", onclick: () => {
      f.abierta = f.consulta = null;
      ir_a(f.desde_temas ? "temas" : f.fuente);
      f.desde_temas = false;
    } }, f.desde_temas ? "Volver a los temas" : POCAS_TABLAS.includes(f.fuente) ? "Volver a sus tablas" : "Volver a la búsqueda"),
    h("div", {}, h("h2", {}, abierta.nombre), h("code", {}, codigo.abrir(consulta))),
    abierta.variables.length > 0 && h("div", { class: "variables" },
      h("h3", {}, "Filtros"),
      h("p", { class: "ayuda" }, "Si no eliges nada en una variable, vienen todos sus valores."),
      abierta.variables.map((v) => panel_variable(v, consulta))),
    f.fuente === "eurostat" && h("label", {}, "Territorios",
      h("select", { value: consulta.nivel, onchange: cambiar("nivel") },
        [["", "Todos, o los del filtro geo"], ["country", "Solo países"], ["nuts1", "Solo grandes regiones (NUTS 1)"], ["nuts2", "Solo regiones (NUTS 2)"],
          ["nuts3", "Solo provincias (NUTS 3)"], ["city", "Solo ciudades"], ["aggregate", "Solo la UE"]].map(([valor, nombre]) =>
          h("option", { value: valor, selected: valor === consulta.nivel }, nombre)))),
    f.fuente === "eurostat" && abierta.variables.some((v) => v.nombre === "geo") && h("label", { class: "linea" },
      h("input", { type: "checkbox", checked: consulta.de_espana, onchange: (e) => { consulta.de_espana = e.target.checked; ha_cambiado(); } }),
      "Quedarse solo con España y sus regiones"),
    h("div", { class: "fila" },
      h("label", {}, "Últimos periodos", h("input", { type: "number", min: 1, value: consulta.ultimos, placeholder: "todos", oninput: cambiar("ultimos") })),
      h("label", {}, "Desde", h("input", { value: consulta.desde, placeholder: "2020", oninput: cambiar("desde") })),
      h("label", {}, "Hasta", h("input", { value: consulta.hasta, placeholder: "2025-03", oninput: cambiar("hasta") }))),
    h("button", { type: "button", class: "principal", onclick: ejecutar }, "Ver datos"),
  ];
}

function panel_variable(variable, consulta) {
  const elegidos = consulta.filtros[variable.nombre] ??= [];
  const cuenta = h("span"), valores = h("div", { class: "valores" });
  const caja = h("details", { class: "variable" });
  const contar = () => {
    cuenta.textContent = elegidos.length === 1 ? String(variable.valores.find((v) => v[1] === elegidos[0])[0])
      : elegidos.length ? `${elegidos.length} de ${variable.valores.length}` : `todos (${variable.valores.length})`;
    caja.classList.toggle("elegida", elegidos.length > 0);
  };
  const poner = (texto = "") => {
    const buscado = sin_tildes(texto);
    const coinciden = variable.valores.filter(([nombre, , siglas]) => sin_tildes(`${nombre} ${siglas}`).includes(buscado))
      .sort((a, b) => elegidos.includes(b[1]) - elegidos.includes(a[1]));
    valores.replaceChildren(...coinciden.slice(0, MAXIMO_VALORES).map(([nombre, clave, siglas]) => h("label", { class: "linea" },
      h("input", { type: "checkbox", checked: elegidos.includes(clave), onchange: (e) => {
        if (e.target.checked) elegidos.push(clave); else elegidos.splice(elegidos.indexOf(clave), 1);
        contar();
        ha_cambiado();
      } }), h("span", {}, nombre, siglas && siglas !== nombre && [" ", h("code", {}, siglas)]))));
    if (coinciden.length > MAXIMO_VALORES) valores.append(h("p", { class: "nota" }, `Hay ${coinciden.length}. Escribe algo para reducirlos.`));
  };
  const dentro = h("div", { class: "dentro" },
    variable.descripcion && variable.descripcion !== variable.nombre && h("p", { class: "ayuda" }, variable.descripcion),
    variable.valores.length > 8 && h("input", { type: "search", placeholder: "Buscar un valor", "aria-label": `Buscar en ${variable.nombre}`, oninput: (e) => poner(e.target.value) }),
    valores);
  caja.append(h("summary", {}, h("span", {}, variable.nombre), cuenta), dentro);
  caja.addEventListener("toggle", () => caja.open && !valores.hasChildNodes() && poner());
  contar();
  return caja;
}

// --- microdatos ---

function panel_micro() {
  const m = estado.micro;
  if (!m.operaciones) cargar_micro();
  const cambiar = (clave) => (e) => { m[clave] = e.target.type === "checkbox" ? e.target.checked : e.target.value.trim(); ha_cambiado(); };
  const varios = m.archivos?.find((a) => a.periodo === m.periodos[0])?.archivos ?? [];
  return [
    h("h2", {}, "Lo que contestó cada hogar o persona"),
    h("p", { class: "ayuda" }, "El INE no deja descargar los microdatos desde una página web. Aquí ves cuáles hay y preparas el código, que tienes que ejecutar en tu ordenador."),
    h("label", {}, "Operación", h("select", { disabled: !m.operaciones, onchange: (e) => elegir_operacion(e.target.value) },
      h("option", { value: "" }, m.operaciones ? "Elige una" : "Cargando…"),
      (m.operaciones ?? []).map((o) => h("option", { value: o.operacion, selected: o.operacion === m.operacion }, `${o.nombre} (${o.desde} - ${o.hasta})`)))),
    m.archivos && h("label", {}, "Periodos (con Ctrl o ⌘ puedes elegir varios)",
      h("select", { multiple: true, size: 8, onchange: (e) => {
        m.periodos = [...e.target.selectedOptions].map((o) => o.value);
        ha_cambiado();
        pintar_panel();
      } }, m.archivos.map((a) => h("option", { value: a.periodo, selected: m.periodos.includes(a.periodo) }, a.periodo)))),
    m.archivos && [
      h("label", {}, "Fichero, si hay varios", h("input", { value: m.fichero, placeholder: "hogar", oninput: cambiar("fichero") })),
      varios.length > 0 && h("p", { class: "ayuda" }, `Archivos de ${m.periodos[0]}: ${varios.join(", ")}. Si dentro hay varios ficheros, el error dice cuáles son.`),
      h("label", {}, "Solo estas variables, si las conoces", h("input", { value: m.columnas, placeholder: "CCAA, GASTOT, FACTOR", oninput: cambiar("columnas") })),
      h("label", { class: "linea" }, h("input", { type: "checkbox", checked: m.etiquetas, onchange: cambiar("etiquetas") }), "Cambiar los códigos por su significado"),
      h("p", { class: "ayuda" }, "Los resultados se calculan con el factor (FACTOR en la EPF, FACTOREL en la EPA), que dice a cuántos representa cada fila."),
    ],
  ].flat();
}

function cargar_micro() {
  en_panel(null, async () => { estado.micro.operaciones = await pedir("microdatos"); });
}

function elegir_operacion(operacion) {
  const m = estado.micro;
  Object.assign(m, { operacion, archivos: null, periodos: [], fichero: "" });
  if (!operacion) { pintar_panel(); ha_cambiado(); return; }
  en_panel(null, async () => {
    const archivos = await pedir("microdatos", operacion);
    if (m.operacion !== operacion) return;
    m.archivos = archivos;
    m.periodos = [archivos[0].periodo];
    if (estado.pestana === "micro") ha_cambiado();
  });
}

// --- juntar datos ---

function panel_dataset() {
  const d = estado.dataset;
  const elegir = (clave, opciones) => h("select", { onchange: (e) => { d[clave] = e.target.value; ha_cambiado(); } },
    opciones.map(([valor, nombre]) => h("option", { value: valor, selected: valor === d[clave] }, nombre)));
  return [
    h("h2", {}, "Varias fuentes en una tabla"),
    h("p", { class: "ayuda" }, "Una fila por territorio y periodo, y una columna por cada dato."),
    h("div", { class: "fila" },
      h("label", {}, "Territorio", elegir("territorio", [["pais", "País"], ["comunidad", "Comunidad"], ["provincia", "Provincia"], ["municipio", "Municipio"]])),
      h("label", {}, "Periodo", elegir("periodo", [["anual", "Anual"], ["trimestral", "Trimestral"], ["mensual", "Mensual"]]))),
    d.columnas.map((c) => h("div", { class: "columna" },
      h("div", {}, h("strong", {}, c.titulo), " ", h("code", {}, codigo.abrir(c.consulta))),
      h("div", { class: "fila" },
        h("label", {}, "Nombre de la columna", h("input", { value: c.nombre, oninput: (e) => { c.nombre = e.target.value.trim(); ha_cambiado(); } })),
        h("label", {}, "Si hay más frecuencia", h("select", { onchange: (e) => { c.como = e.target.value; ha_cambiado(); } },
          [["", "no la hay"], ["media", "media"], ["suma", "suma"], ["ultimo", "último dato"]].map(([valor, nombre]) =>
            h("option", { value: valor, selected: valor === c.como }, nombre))))),
      h("label", {}, "Territorio, si los datos no lo dicen", h("input", { value: c.lugar, placeholder: "España", oninput: (e) => { c.lugar = e.target.value.trim(); ha_cambiado(); } })),
      h("button", { type: "button", class: "enlace", onclick: () => { d.columnas.splice(d.columnas.indexOf(c), 1); pintar_panel(); ha_cambiado(); } }, "Quitar"))),
    d.columnas.length ? h("button", { type: "button", class: "principal", onclick: ejecutar }, "Juntar")
      : h("p", {}, "Aún no hay datos. Abre una tabla o una serie, mira sus datos y pulsa «Añadir a Juntar datos»."),
    !d.columnas.length && h("button", { type: "button", class: "boton", onclick: () => {
      d.columnas = structuredClone(DATASET);
      Object.assign(d, { territorio: "comunidad", periodo: "anual" });
      pintar_panel();
      ha_cambiado();
    } }, "Cargar un ejemplo: paro y población"),
  ].flat();
}

function anadir_al_dataset() {
  const f = estado.fuentes[estado.pestana];
  const { columnas } = estado.dataset;
  let numero = columnas.length + 1;
  while (columnas.some((c) => c.nombre === `dato_${numero}`)) numero++;
  columnas.push({ nombre: `dato_${numero}`, como: "", lugar: "", titulo: f.abierta.nombre, consulta: structuredClone(f.consulta) });
  ir_a("dataset");
}

// --- mapas ---

function panel_mapa() {
  const m = estado.mapa;
  const cambiar = (clave) => (e) => {
    m[clave] = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    ha_cambiado();
    if (e.type === "change" && e.target.tagName !== "INPUT" || e.target.type === "radio") pintar_panel();
  };
  const elegir = (clave, opciones) => h("select", { onchange: cambiar(clave) },
    opciones.map(([valor, nombre]) => h("option", { value: valor, selected: valor === m[clave] }, nombre)));
  const radio = (clave, valor, nombre) => h("label", { class: "linea" },
    h("input", { type: "radio", name: clave, value: valor, checked: m[clave] === valor, onchange: cambiar(clave) }), nombre);
  const de_seccion = ["distrito", "seccion"].includes(m.nivel);
  const puntos = m.que === "puntos";
  return [
    h("h2", {}, "Límites de territorios"),
    h("p", { class: "ayuda" }, "Para pintar datos en un mapa, abre una tabla y elige la vista Mapa."),
    h("div", { class: "fila" }, radio("que", "limites", "Ver los límites"), radio("que", "puntos", "Situar puntos")),
    !puntos && [
      h("label", {}, "Territorios", elegir("nivel", [["pais", "Países de Europa"], ["comunidad", "Comunidades"], ["provincia", "Provincias"],
        ["municipio", "Municipios"], ["distrito", "Distritos censales"], ["seccion", "Secciones censales"]])),
      ["comunidad", "provincia"].includes(m.nivel) && h("label", { class: "linea" },
        h("input", { type: "checkbox", checked: m.europa, onchange: cambiar("europa") }), "Las de toda Europa"),
      (m.nivel === "municipio" || de_seccion) && h("label", {}, m.nivel === "municipio" ? "Provincia (si no, toda España)" : "Provincia",
        h("input", { value: m.provincia, placeholder: "Lugo", oninput: cambiar("provincia") })),
      de_seccion && h("div", { class: "fila" },
        h("label", {}, "O municipio", h("input", { value: m.municipio, placeholder: "Lugo", oninput: cambiar("municipio") })),
        h("label", {}, "Año", h("input", { type: "number", min: 2007, value: m.anyo, placeholder: "último", oninput: cambiar("anyo") }))),
      de_seccion && h("p", { class: "ayuda" }, "Solo funcionan si has abierto la página en tu ordenador con construir.py. El INE no deja pedirlas desde una web publicada."),
      h("div", { class: "fila" }, radio("como", "dibujo", "Dibujados"), radio("como", "lista", "En una lista, para descargar")),
    ],
    puntos && [
      h("label", {}, "Puntos: nombre, latitud, longitud", h("textarea", { rows: 6, oninput: cambiar("puntos") }, m.puntos)),
      h("label", {}, "En qué", elegir("situar_en", [["comunidad", "Comunidad"], ["provincia", "Provincia"], ["municipio", "Municipio"], ["seccion", "Sección censal"]])),
      m.situar_en === "seccion" && h("label", {}, "Municipio en el que están", h("input", { value: m.municipio, placeholder: "Madrid", oninput: cambiar("municipio") })),
    ],
    h("button", { type: "button", class: "principal", onclick: ejecutar }, puntos ? "Situar" : "Ver"),
  ].flat();
}

// --- más ejemplos ---

function panel_ejemplos() {
  return [
    h("h2", {}, "Más ejemplos"),
    h("p", { class: "ayuda" }, "Elige uno para ejecutarlo. Después puedes cambiar el código."),
    ...EJEMPLOS.map(([grupo, ejemplos]) => h("div", {}, h("h3", {}, grupo), h("ul", { class: "lista" }, ejemplos.map(([nombre, texto]) =>
      h("li", {}, h("button", { type: "button", onclick: () => { estado.ejemplo = texto; ha_cambiado(); ejecutar(); } }, nombre)))))),
  ];
}

// --- código ---

function generar() {
  const { pestana, dataset, mapa, micro } = estado;
  if (consulta_actual()) return codigo.de_consulta(consulta_actual(), vista, tabla);
  if (pestana === "dataset" && dataset.columnas.length) return codigo.de_dataset(dataset, vista);
  if (pestana === "mapa") {
    return mapa.que === "puntos" ? codigo.de_puntos({ ...mapa, nivel: mapa.situar_en }) : codigo.de_mapa(mapa);
  }
  if (pestana === "micro" && micro.periodos.length) return codigo.de_microdatos(micro);
  if (pestana === "ejemplos") return estado.ejemplo;
  return "";
}

function escribir_codigo() {
  try {
    generado = generar();
  } catch (error) {
    generado = `# ${error.message}\n`;
  }
  $("editor").value = generado;
  codigo_cambiado();
  escribir_direccion();
  guardar_dataset();
}

function codigo_cambiado() {
  const editor = $("editor");
  $("editado").hidden = editor.value === generado;
  $("copiar").disabled = $("ejecutar").disabled = !editor.value.trim();
  editor.style.height = "auto";
  editor.style.height = `${Math.min(editor.scrollHeight + 4, 460)}px`;
}

// Al tocar un filtro, el resultado que se ve ya no es el del código
function ha_cambiado() {
  if (tabla || ejecutando) {
    ultima_ejecucion++;   // lo que esté en marcha ya no sirve
    ejecutando = false;
    tabla = null;
    vista = "tabla";
    vaciar("Has cambiado lo que se pide. Vuelve a pulsar el botón para ver el resultado.");
  }
  escribir_codigo();
}

async function ejecutar() {
  const esta = ++ultima_ejecucion, texto = $("editor").value, pestana = estado.pestana;
  const a_mano = texto !== generado;
  ejecutando = true;
  $("resultado").replaceChildren(h("div", { class: "vacio" }, h("strong", {}, "Descargando los datos…"),
    h("p", {}, "El INE envía despacio las tablas grandes. Con filtros o menos periodos tarda segundos."),
    h("div", {}, h("button", { type: "button", class: "boton", onclick: cancelar }, "Cancelar"))));
  try {
    const aparte = vista === "auditoria" && !a_mano;
    const resultado = await pedir("ejecutar", texto, aparte ? "auditoria" : "datos");
    if (esta !== ultima_ejecucion || estado.pestana !== pestana) return;
    ejecutando = false;
    resultado.cual = aparte ? "auditoria" : "datos";
    if (aparte || (vista === "mapa" && resultado.tipo === "imagen" && !a_mano)) return mostrar(resultado);
    vista = "tabla";
    tabla = resultado.tipo === "tabla" ? Object.assign(resultado, { a_mano }) : null;
    mostrar(resultado);
  } catch (error) {
    if (error instanceof Cancelada || esta !== ultima_ejecucion || estado.pestana !== pestana) return;
    ejecutando = false;
    mostrar_mal(error.message, tabla && ["mapa", "auditoria"].includes(vista));
  }
}

// --- resultado ---

function vaciar(aviso) {
  const f = estado.fuentes[estado.pestana];
  const texto = aviso ?? (f?.abierta ? "Elige los filtros y pulsa «Ver datos»." : f ? "Busca un dato a la izquierda. Aquí verás la tabla, el gráfico y el mapa."
    : estado.pestana === "micro" ? "Elige una operación y copia el código para tu ordenador." : "Elige a la izquierda qué quieres ver.");
  $("resultado").replaceChildren(h("div", { class: "vacio" }, h("p", {}, texto)));
}

function mostrar_mal(mensaje, con_vistas = false) {
  $("resultado").replaceChildren(...[con_vistas && cabecera(null), h("p", { class: "mensaje mal", role: "alert" }, mensaje)].filter(Boolean));
}

function cambiar_vista(nueva_vista) {
  vista = nueva_vista;
  if (tabla.a_mano) return mostrar(tabla);
  escribir_codigo();
  if (["mapa", "auditoria"].includes(vista)) ejecutar(); else mostrar(tabla);
}

function cabecera(resultado) {
  const de_fuente = consulta_actual() && tabla && !tabla.a_mano;
  // auditar() solo tiene otra vía para comprobar los datos de estas fuentes
  const comprobables = estado.pestana === "dataset" ? estado.dataset.columnas.map((c) => c.consulta.fuente) : [consulta_actual()?.fuente];
  const se_comprueba = tabla && !tabla.a_mano && comprobables.some((fuente) => ["ine", "eurostat", "bde"].includes(fuente));
  const vistas = tabla ? [["tabla", "Tabla"], tabla.grafico && ["grafico", "Gráfico"], de_fuente && tabla.mapa && ["mapa", "Mapa"],
    se_comprueba && ["auditoria", "Comprobar con la fuente"]].filter(Boolean) : [];
  const que = vista === "auditoria" && resultado?.tipo === "tabla" ? resultado : tabla;
  return h("div", { class: "cabecera" },
    vistas.length > 1 && h("div", { class: "vistas", role: "group", "aria-label": "Cómo verlo" }, vistas.map(([clave, nombre]) =>
      h("button", { type: "button", "aria-pressed": String(clave === vista), onclick: () => cambiar_vista(clave) }, nombre))),
    resultado?.tipo === "tabla" && vista !== "grafico" && h("span", { class: "nota" }, `${resultado.filas.toLocaleString("es-ES")} filas${resultado.filas > resultado.datos.length ? `. Se ven las ${resultado.datos.length} primeras` : ""}`),
    h("div", { class: "acciones" },
      de_fuente && h("button", { type: "button", class: "boton", onclick: anadir_al_dataset }, "Añadir a Juntar datos"),
      que && h("button", { type: "button", class: "boton", onclick: () => descargar(que.cual) }, que.geo ? "Descargar GeoJSON" : "Descargar CSV"),
      resultado?.png && h("button", { type: "button", class: "boton", onclick: () => guardar("grafico.png", bytes(resultado.png)) }, "Descargar imagen"),
      resultado?.ficheros.map((f) => h("button", { type: "button", class: "boton", onclick: () => guardar(f.nombre, bytes(f.base64)) }, `Descargar ${f.nombre}`))));
}

function mostrar(resultado) {
  const zona = $("resultado");
  const cuerpo = [];
  if (resultado.tipo === "imagen") cuerpo.push(h("img", { src: `data:image/png;base64,${resultado.png}`, alt: "Dibujo que ha hecho el código" }));
  else if (resultado.tipo === "tabla") cuerpo.push(vista === "grafico" ? dibujar(resultado.grafico, zona.clientWidth - 38) : hacer_tabla(resultado));
  else if (resultado.texto) cuerpo.push(h("pre", {}, resultado.texto));
  else if (!resultado.impreso) cuerpo.push(h("p", { class: "nota" }, "El código ha terminado y no devuelve nada. Escribe en la última línea lo que quieras ver."));
  zona.replaceChildren(cabecera(resultado),
    ...resultado.avisos.map((aviso) => h("p", { class: "mensaje aviso" }, aviso)),
    ...(resultado.impreso ? [h("pre", {}, resultado.impreso)] : []),
    ...(vista === "auditoria" && resultado.impreso?.includes("no encontrado") ? [h("p", { class: "nota" },
      "«No encontrado» no quiere decir que esté mal: la fuente no da ese dato por el otro camino. El Banco de España, por ejemplo, solo guarda allí los últimos años.")] : []),
    ...cuerpo,
    ...(resultado.citas.length ? [h("div", { class: "citas" }, resultado.citas.map((cita) => h("p", {}, cita)))] : []));
}

// Los códigos y lo que no cambia de una fila a otra se quitan de en medio, si no se pide
function hacer_tabla(resultado) {
  const { columnas, numericas, datos, iguales, orden } = resultado;
  const son = columnas.map((c) => numericas.includes(c));
  const sobra = columnas.map((c) => c in iguales || (c.endsWith("_codigo") && columnas.includes(c.slice(0, -7))));
  const ocultas = sobra.every(Boolean) ? 0 : sobra.filter(Boolean).length;
  const se_ve = (_, i) => todas_las_columnas || !ocultas || !sobra[i];
  const fijas = Object.entries(iguales).filter(([c, valor]) => valor && c !== "fuente" && !c.endsWith("_codigo"));
  const ordenar = async (columna) => {
    const descendente = orden?.columna === columna && !orden.descendente;
    try {
      resultado.datos = await pedir("ordenar", resultado.cual, columna, descendente);
      resultado.orden = { columna, descendente };
      const antes = $("resultado").querySelector(".resultado-tabla");
      if (antes?.dataset.de === String(resultado.numero)) antes.replaceWith(hacer_tabla(resultado));
    } catch (error) {
      if (!(error instanceof Cancelada)) mostrar_mal(error.message, true);
    }
  };
  resultado.numero ??= ++numero_resultado;
  return h("div", { class: "resultado-tabla", "data-de": resultado.numero },
    ocultas > 0 && h("p", { class: "nota fijas" },
      !todas_las_columnas && fijas.length > 0 && `En todas las filas, ${fijas.map(([c, valor]) => `${c}: ${valor}`).join(" · ")}. `,
      h("button", { type: "button", class: "enlace", onclick: (e) => {
        todas_las_columnas = !todas_las_columnas;
        e.target.closest(".resultado-tabla").replaceWith(hacer_tabla(resultado));
      } }, todas_las_columnas ? "Ocultar los códigos y lo que no cambia" : ocultas === 1 ? "Ver también la columna oculta" : `Ver también las ${ocultas} columnas ocultas`)),
    h("div", { class: "tabla", tabindex: 0, role: "region", "aria-label": "Datos" }, h("table", {},
    h("thead", {}, h("tr", {}, columnas.map((c, i) => se_ve(c, i) && h("th", { scope: "col", class: son[i] ? "numero" : null,
      "aria-sort": orden?.columna === c ? (orden.descendente ? "descending" : "ascending") : null },
    h("button", { type: "button", title: "Ordenar", onclick: () => ordenar(c) }, c, orden?.columna === c ? (orden.descendente ? " ↓" : " ↑") : ""))))),
    h("tbody", {}, datos.map((fila) => h("tr", {}, fila.map((valor, i) => {
      if (!se_ve(valor, i)) return null;
      const texto = valor === null ? "" : son[i] ? valor.toLocaleString("es-ES", { maximumFractionDigits: 6, useGrouping: ["valor", "publicado"].includes(columnas[i]) }) : String(valor);
      return h("td", { class: son[i] ? "numero" : null, title: texto.length > 45 ? texto : null }, texto);
    })))))));
}
let numero_resultado = 0;

async function descargar(cual) {
  try {
    const { nombre, texto } = await pedir("descargar", cual);
    guardar(nombre, texto);
  } catch (error) {
    if (!(error instanceof Cancelada)) mostrar_mal(error.message);
  }
}

const bytes = (base64) => Uint8Array.from(atob(base64), (letra) => letra.charCodeAt(0));

function guardar(nombre, contenido) {
  const direccion = URL.createObjectURL(new Blob([contenido]));
  h("a", { href: direccion, download: nombre }).click();
  setTimeout(() => URL.revokeObjectURL(direccion), 10_000);
}

// --- para no perder el trabajo ---

const es_texto = (v) => typeof v === "string", es_valor = (v) => es_texto(v) || typeof v === "number";

// Lo que viene de una dirección o de otro día puede estar mal. Solo se coge lo que se conoce
function leer_consulta(c) {
  if (!Object.hasOwn(codigo.FUENTES, c?.fuente ?? "") || !["tabla", "serie"].includes(c.funcion)) return null;
  if (!Array.isArray(c.ids) || !c.ids.length || !c.ids.every(es_texto)) return null;
  const filtros = Object.fromEntries(Object.entries(c.filtros ?? {}).filter(([, v]) => Array.isArray(v) && v.length && v.every(es_valor)));
  const resto = Object.fromEntries(["nivel", "ultimos", "desde", "hasta"].map((clave) => [clave, es_texto(c[clave]) ? c[clave] : ""]));
  if (!/^\d*$/.test(resto.ultimos)) resto.ultimos = "";
  return { fuente: c.fuente, funcion: c.funcion, ids: c.ids, filtros, ...resto, de_espana: c.de_espana === true };
}

function escribir_direccion() {
  const { pestana, temas } = estado;
  const partes = new URLSearchParams({ ver: pestana });
  if (pestana === "temas" && temas.elegido) partes.set("tema", temas.elegido);
  const consulta = consulta_actual() && leer_consulta(consulta_actual());
  if (consulta) partes.set("consulta", JSON.stringify(consulta, (_, v) => (v === "" || v === false ? undefined : v)));
  history.replaceState(null, "", `#${partes}`);
}

async function leer_direccion() {
  const partes = new URLSearchParams(location.hash.slice(1));
  const pestana = Object.hasOwn(PESTANAS, partes.get("ver")) ? partes.get("ver") : "temas";
  let consulta = null;
  try { consulta = leer_consulta(JSON.parse(partes.get("consulta"))); } catch { /* una dirección a medias */ }
  if (partes.get("tema")) estado.temas.elegido = partes.get("tema");
  const f = estado.fuentes[pestana];
  if (f && consulta?.fuente === pestana) {
    f.abierta = f.consulta = null;
    ir_a(pestana);
    vaciar("Abriendo la consulta que tenías…");
    await en_panel(null, () => abrir(f, consulta.ids, consulta));
    if (f.abierta && estado.pestana === pestana) ejecutar();
  } else {
    ir_a(pestana);
  }
}

const GUARDADO = "datos_publicos.juntar";

function guardar_dataset() {
  try { localStorage.setItem(GUARDADO, JSON.stringify(estado.dataset)); } catch { /* el navegador no deja guardar */ }
}

function recuperar_dataset() {
  try {
    const { territorio, periodo, columnas } = JSON.parse(localStorage.getItem(GUARDADO));
    const validas = columnas.map((c) => ({ nombre: String(c.nombre), titulo: String(c.titulo), lugar: String(c.lugar),
      como: ["media", "suma", "ultimo"].includes(c.como) ? c.como : "", consulta: leer_consulta(c.consulta) })).filter((c) => c.consulta);
    Object.assign(estado.dataset, {
      territorio: ["pais", "comunidad", "provincia", "municipio"].includes(territorio) ? territorio : "comunidad",
      periodo: ["anual", "trimestral", "mensual"].includes(periodo) ? periodo : "anual", columnas: validas });
  } catch { /* no había nada, o está estropeado */ }
}

// --- la página ---

$("ejecutar").onclick = ejecutar;
$("deshacer").onclick = escribir_codigo;
$("editor").oninput = codigo_cambiado;
$("editor").onkeydown = (evento) => {
  if (evento.key === "Enter" && (evento.ctrlKey || evento.metaKey)) { evento.preventDefault(); ejecutar(); }
};
$("copiar").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("editor").value);
  } catch {
    $("editor").select();
    document.execCommand("copy");
  }
  $("copiar").textContent = "Copiado";
  setTimeout(() => { $("copiar").textContent = "Copiar"; }, 1500);
};
let espera;
addEventListener("resize", () => {
  clearTimeout(espera);
  espera = setTimeout(() => { if (tabla && vista === "grafico") mostrar(tabla); }, 150);
});

let fecha_copia = "";
fetch("copias/fecha.json").then((r) => r.json()).then((fecha) => { fecha_copia = fecha.split("-").reverse().join("/"); }).catch(() => {});

recuperar_dataset();
arrancar();
leer_direccion();
addEventListener("hashchange", leer_direccion);
