// Dibuja en SVG lo que prepara grafico() en puente.py.
import { h, numero } from "./util.js";

const NS = "http://www.w3.org/2000/svg";
function s(nombre, atributos = {}, contenido) {
  const nodo = document.createElementNS(NS, nombre);
  for (const [clave, valor] of Object.entries(atributos)) nodo.setAttribute(clave, valor);
  if (contenido !== undefined) nodo.textContent = contenido;
  return nodo;
}

const corto = (n) => Math.abs(n) >= 1e6
  ? n.toLocaleString("es-ES", { notation: "compact", maximumFractionDigits: 2 }) : numero(n);

export function dibujar(grafico, ancho) {
  const caja = h("figure", { class: "grafico" });
  if (grafico.unidad) caja.append(h("p", { class: "unidad" }, grafico.unidad + (grafico.periodo ? ` · ${grafico.periodo}` : "")));
  if (grafico.tipo === "barras") caja.append(barras(grafico));
  else {
    if (grafico.lineas.length > 1) {
      caja.append(h("ul", { class: "leyenda" }, grafico.lineas.map((l, i) =>
        h("li", {}, h("i", { style: `background:var(--serie-${i + 1})` }), l.nombre))));
    }
    caja.append(lineas(grafico.lineas, ancho));
  }
  if (grafico.nota) caja.append(h("p", { class: "nota" }, grafico.nota));
  return caja;
}

function barras({ barras }) {
  const minimo = Math.min(0, ...barras.map((b) => b[1])), maximo = Math.max(0, ...barras.map((b) => b[1]));
  const largo = maximo - minimo || 1, cero = (-minimo / largo) * 100;
  return h("div", { class: "barras", role: "list" }, barras.map(([nombre, valor]) => {
    const parte = (Math.abs(valor) / largo) * 100;
    return h("div", { class: "barra", role: "listitem", title: `${nombre}: ${numero(valor)}` },
      h("span", { class: "etiqueta" }, nombre),
      h("span", { class: "pista" }, h("i", {
        class: valor < 0 ? "negativa" : "",
        style: `left:${valor < 0 ? cero - parte : cero}%;width:${parte}%`,
      })),
      h("b", {}, corto(valor)));
  }));
}

function marcas(minimo, maximo, cuantas = 5) {
  const bruto = (maximo - minimo || Math.abs(maximo) || 1) / cuantas;
  const base = 10 ** Math.floor(Math.log10(bruto));
  const paso = [1, 2, 5, 10].map((n) => n * base).find((n) => n >= bruto);
  const lista = [];
  for (let k = Math.floor(minimo / paso); k * paso < maximo + paso; k++) lista.push(+(k * paso).toPrecision(12));
  return lista.length > 1 ? lista : [lista[0] - paso, ...lista];
}

function lineas(series, ancho) {
  const alto = Math.max(260, Math.min(380, ancho * 0.5));
  const puntos = series.map((serie) => serie.x.map((x, i) => (
    { t: Date.parse(x), y: serie.y[i], periodo: serie.periodos[i] })));
  const todos = puntos.flat();
  let y0 = Infinity, y1 = -Infinity, t0 = Infinity, t1 = -Infinity;
  for (const p of todos) {
    y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); t0 = Math.min(t0, p.t); t1 = Math.max(t1, p.t);
  }
  const eje = marcas(y0, y1);
  const izquierda = 16 + 7 * Math.max(...eje.map((n) => corto(n).length));
  const margen = { arriba: 12, derecha: 18, abajo: 28 };
  const X = (t) => izquierda + ((t - t0) / (t1 - t0 || 1)) * (ancho - izquierda - margen.derecha);
  const Y = (y) => alto - margen.abajo
    - ((y - eje[0]) / (eje.at(-1) - eje[0])) * (alto - margen.arriba - margen.abajo);

  const svg = s("svg", { viewBox: `0 0 ${ancho} ${alto}`, width: ancho, height: alto, role: "img",
    "aria-label": "Gráfico de líneas. Los mismos datos están en la pestaña Tabla." });
  for (const n of eje) {
    svg.append(s("line", { x1: izquierda, x2: ancho - margen.derecha, y1: Y(n), y2: Y(n), class: "rejilla" }),
      s("text", { x: izquierda - 8, y: Y(n) + 4, "text-anchor": "end" }, corto(n)));
  }
  const fechas = [...new Map(todos.map((p) => [p.t, p.periodo])).entries()].sort((a, b) => a[0] - b[0]);
  const caben = Math.max(2, Math.min(7, Math.floor((ancho - izquierda) / 90)));
  const cada = Math.max(1, Math.ceil((fechas.length - 1) / (caben - 1)));
  fechas.forEach(([t, periodo], i) => {
    if (i % cada) return;
    svg.append(s("text", { x: X(t), y: alto - 8,
      "text-anchor": i === 0 ? "start" : X(t) > ancho - 45 ? "end" : "middle" }, periodo));
  });
  puntos.forEach((serie, i) => {
    svg.append(s("path", { d: serie.map((p, k) => `${k ? "L" : "M"}${X(p.t).toFixed(1)} ${Y(p.y).toFixed(1)}`).join(""),
      class: "linea", style: `stroke:var(--serie-${i + 1})` }));
  });

  // Al pasar por encima, los valores de la fecha más cercana
  const guia = s("line", { y1: margen.arriba, y2: alto - margen.abajo, class: "guia", visibility: "hidden" });
  const discos = s("g");
  svg.append(guia, discos);
  const globo = h("div", { class: "globo", hidden: true });
  const caja = h("div", { class: "lienzo" }, svg, globo);
  caja.addEventListener("pointermove", (evento) => {
    const x = (evento.clientX - svg.getBoundingClientRect().left) * (ancho / svg.getBoundingClientRect().width);
    const [t, periodo] = fechas.reduce((a, b) => (Math.abs(X(b[0]) - x) < Math.abs(X(a[0]) - x) ? b : a));
    guia.setAttribute("x1", X(t)); guia.setAttribute("x2", X(t));
    guia.setAttribute("visibility", "visible");
    discos.replaceChildren();
    const filas = [];
    puntos.forEach((serie, i) => {
      const p = serie.find((q) => q.t === t);
      if (!p) return;
      discos.append(s("circle", { cx: X(t), cy: Y(p.y), r: 4.5, class: "disco", style: `fill:var(--serie-${i + 1})` }));
      filas.push([p.y, h("div", {}, h("i", { style: `background:var(--serie-${i + 1})` }),
        h("span", {}, series[i].nombre || "Valor"), h("b", {}, numero(p.y)))]);
    });
    filas.sort((a, b) => b[0] - a[0]);
    globo.replaceChildren(h("strong", {}, periodo), ...filas.map((f) => f[1]));
    globo.hidden = false;
    const mitad = X(t) > ancho / 2;
    globo.style.left = mitad ? "" : `${X(t) + 14}px`;
    globo.style.right = mitad ? `${ancho - X(t) + 14}px` : "";
  });
  caja.addEventListener("pointerleave", () => {
    guia.setAttribute("visibility", "hidden"); discos.replaceChildren(); globo.hidden = true;
  });
  return caja;
}
