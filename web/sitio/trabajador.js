// Python en el navegador. Va en un hilo aparte para que la página no se quede parada.
const VERSION = "314.0.8";
const PYODIDE = `https://cdn.jsdelivr.net/pyodide/v${VERSION}/full/`;
const NECESITA_MAPAS = /\b(Mapas|Inundaciones)\b|geopandas/;
const NECESITA_DIBUJO = /poner_fuente|matplotlib|\.plot\b/;

const avisar = (texto) => postMessage({ estado: texto });
let pyodide, atender;

async function preparar() {
  avisar("Descargando Python. La primera vez tarda un poco");
  const { loadPyodide } = await import(`${PYODIDE}pyodide.mjs`);
  pyodide = await loadPyodide({ indexURL: PYODIDE });
  const carpeta = new URL("paquetes/", self.location.href).href;
  const propios = await (await fetch(`${carpeta}lista.json`)).json();
  avisar("Descargando pandas y la librería");
  await cargar(["pandas", "requests", "tzdata", ...propios.map((nombre) => carpeta + nombre)]);
  pyodide.FS.writeFile("/lib/puente.py", await (await fetch("puente.py")).text());
  pyodide.globals.set("copias", new URL("copias", self.location.href).href);
  // Abierta con construir.py hay un servidor que pide por ella las secciones censales
  const en_casa = ["localhost", "127.0.0.1"].includes(self.location.hostname);
  pyodide.globals.set("servidor", en_casa ? self.location.origin : "");
  pyodide.runPython(`
import os, sys
sys.path.insert(0, "/lib")
os.makedirs("/trabajo", exist_ok=True)
os.chdir("/trabajo")
import puente
puente.instalar(copias, servidor)
`);
  atender = pyodide.pyimport("puente").atender;
  postMessage({ preparado: true });
}

async function cargar(paquetes) {
  const errores = [];
  await pyodide.loadPackage(paquetes, { messageCallback() {}, errorCallback: (e) => errores.push(e) });
  if (errores.length) throw new Error(errores.join("\n"));
}

const listo = preparar().catch((error) => {
  postMessage({ roto: String(error.message || error) });
  throw error;
});
listo.catch(() => {});

let turno = listo;
onmessage = ({ data: { id, funcion, argumentos } }) => {
  turno = turno.then(async () => {
    try {
      if (funcion === "ejecutar") {
        const codigo = argumentos[0];
        const paquetes = NECESITA_MAPAS.test(codigo) ? ["geopandas", "matplotlib"]
          : NECESITA_DIBUJO.test(codigo) ? ["matplotlib"] : [];
        if (paquetes.some((p) => !pyodide.loadedPackages[p])) {
          avisar("Descargando lo necesario para dibujar");
          await cargar(paquetes);
          if (paquetes.includes("geopandas")) pyodide.runPython("puente.instalar_mapas()");
        }
      }
      avisar("Trabajando");
      postMessage({ id, respuesta: JSON.parse(atender(JSON.stringify([funcion, argumentos]))) });
    } catch (error) {
      // Los errores del código llegan en la respuesta. Uno que salte aquí ha roto Python
      postMessage({ id, respuesta: { mal: String(error.message || error) }, roto_al_ejecutar: Boolean(atender) });
    }
  });
};
