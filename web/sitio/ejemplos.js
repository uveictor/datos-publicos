// Lo que no tiene botones propios en la página, para partir de ello.
const INE = "from datos_publicos import INE\n\nine = INE()\n";
const EUROSTAT = "from datos_publicos import Eurostat\n\neurostat = Eurostat()\n";
const BDE = "from datos_publicos import BancoEspana\n\nbde = BancoEspana()\n";

export const EJEMPLOS = [
  ["INE", [
    ["Qué usar en cada caso", `${INE}ine.info()\n`],
    ["Todo lo que hay de una operación", `${INE}ine.info("EPF")\n`],
    ["Todas las operaciones", `${INE}ine.operaciones()\n`],
    ["Las tablas de una operación", `${INE}ine.tablas("EPF", contiene="comunidad")\n`],
    ["Las variables de una operación", `${INE}ine.variables("IPC")\n`],
    ["Los valores de una variable", `${INE}ine.valores("Tipo de dato", "IPC")\n`],
    ["Los identificadores de las series de una tabla", `${INE}ine.tabla(2852).series({"Provincias": "Madrid"})\n`],
    ["Buscar series por lo que miden", `${INE}series = ine.series("IPC", {"Total Nacional": "Total Nacional",\n                            "Tipo de dato": "Variación anual"})\nine.serie(series["serie_id"][:5]).datos(ultimos=12)\n`],
    ["Hasta qué detalle llega una tabla", `${INE}ine.tabla(2852).nivel()\n`],
    ["Cualquier función de la API", `${INE}ine.api("DATOS_SERIE", "IPC290750", nult=5)\n`],
  ]],
  ["Eurostat", [
    ["Los temas", `${EUROSTAT}eurostat.temas("tourism")\n`],
    ["Todos los países, en el último año", `${EUROSTAT}tabla = eurostat.tabla("une_rt_a")\ntabla.datos({"sex": "Total", "age": "Y15-74", "unit": "PC_ACT"}, nivel="country", ultimos=1)\n`],
    ["Solo las regiones", `${EUROSTAT}tabla = eurostat.tabla("demo_r_d2jan")\ntabla.datos({"sex": "Total", "age": "Total"}, nivel="nuts2", ultimos=1)\n`],
  ]],
  ["Banco de España", [
    ["Los temas", `${BDE}bde.temas()\n`],
    ["Las series de un tema", `${BDE}bde.series(tema="Tipos de cambio", contiene="dólar")\n`],
    ["Un cuadro entero", `${BDE}cuadro = bde.tabla("TC_1_1")\ncuadro.datos(ultimos=1)\n`],
  ]],
  ["Zonas inundables", [
    ["El mapa de un municipio", "from datos_publicos import Inundaciones\n\nInundaciones().pintar(\"Paiporta\")\n"],
    ["Si un sitio está en zona inundable", `import pandas as pd
from datos_publicos import Inundaciones

sitios = pd.DataFrame({"sitio": ["Paiporta, junto al barranco", "Puerta del Sol"],
                       "latitud": [39.4287, 40.4169], "longitud": [-0.4178, -3.7035]})
Inundaciones().situar(sitios)
`],
    ["Habitantes afectados por municipio", "from datos_publicos import Inundaciones\n\nInundaciones().poblacion(100)\n"],
  ]],
  ["Juntar y dibujar", [
    ["Inflación y tipo de las hipotecas en un gráfico", `from datos_publicos import INE, Agregador, BancoEspana, poner_fuente

inflacion = INE().serie("IPC290750")
hipotecas = BancoEspana().serie("D_1T9H0000")

base = Agregador("pais", "mensual")
base.anadir("inflacion", inflacion.datos(desde=2015))
base.anadir("hipotecas", hipotecas.datos(desde=2015), territorio="España")
grafico = base.datos().plot(x="fecha", y=["inflacion", "hipotecas"], title="Inflación y tipo de las hipotecas (%)")
poner_fuente(grafico, inflacion, hipotecas)
`],
    ["Un mapa de la tasa de paro", `from datos_publicos import INE, Mapas

df = INE().tabla(65334).datos({"Sexo": "Ambos sexos", "Edad": "Total"}, ultimos=1)
Mapas().pintar(df, titulo=f"Tasa de paro, {df['periodo'].iloc[0]}", unidad="%")
`],
  ]],
];

// Paro por comunidad, del INE, con la población, de Eurostat
export const DATASET = [
  { nombre: "paro", como: "media", lugar: "", titulo: "Tasas de paro por comunidad (INE)",
    consulta: { fuente: "ine", funcion: "tabla", ids: ["65334"],
      filtros: { Sexo: ["Ambos sexos"], Edad: ["Total"] }, desde: "2022" } },
  { nombre: "poblacion", como: "", lugar: "", titulo: "Población por región (Eurostat)",
    consulta: { fuente: "eurostat", funcion: "tabla", ids: ["demo_r_d2jan"],
      filtros: { sex: ["Total"], age: ["Total"] }, nivel: "nuts2", de_espana: true, desde: "2022" } },
];
