// Crea un elemento. Los textos nunca se interpretan como HTML.
export function h(nombre, atributos = {}, ...hijos) {
  const nodo = document.createElement(nombre);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (clave.startsWith("on")) nodo.addEventListener(clave.slice(2), valor);
    else if (clave === "value" || clave === "checked" || clave === "hidden" || clave === "disabled") nodo[clave] = valor;
    else if (valor !== false && valor != null) nodo.setAttribute(clave, valor === true ? "" : valor);
  }
  nodo.append(...hijos.flat().filter((hijo) => hijo != null && hijo !== false));
  return nodo;
}

export const numero = (n) => n.toLocaleString("es-ES", { maximumFractionDigits: 4, useGrouping: "always" });

export const sin_tildes = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
