"""Dibuja un mapa con cada territorio del color de su dato."""
from io import BytesIO

import numpy as np
from matplotlib import pyplot as plt
from matplotlib.colors import Normalize, TwoSlopeNorm
from matplotlib.patches import Patch, Rectangle
from shapely.geometry import box

EUROPA = "EPSG:3035"      # las dos conservan las distancias, y la primera también las áreas
PENINSULA = "EPSG:25830"
CANARIAS = "EPSG:4083"
SIN_DATO = "#d9d9d9"
# Lo que se ve de Europa, en metros. Fuera quedan la Guayana, las Azores...
MARCO_EUROPA = (2_500_000, 7_400_000), (1_350_000, 5_500_000)


def dibujar(mapa, europa, titulo, unidad, colores):
    """mapa: GeoDataFrame con la columna 'valor'"""
    figura, grafico = plt.subplots(figsize=(8, 7))
    if europa:
        mapa = mapa.to_crs(EUROPA)
    else:
        mapa = _acercar_canarias(mapa, grafico)

    # Con valores a los dos lados del cero, un color para cada lado
    minimo, maximo = mapa["valor"].min(), mapa["valor"].max()
    if minimo < 0 < maximo:
        escala, colores = TwoSlopeNorm(0, minimo, maximo), colores or "RdBu_r"
    else:
        escala, colores = Normalize(minimo, maximo), colores or "Blues"

    # Con miles de territorios, una línea normal taparía los colores
    linea = 0.4 if len(mapa) < 400 else 0.05
    mapa.plot("valor", ax=grafico, cmap=colores, norm=escala, linewidth=linea, edgecolor="gray",
              missing_kwds={"color": SIN_DATO}, legend=True,
              legend_kwds={"label": unidad, "shrink": 0.6})
    if europa:
        grafico.set_xlim(*MARCO_EUROPA[0])
        grafico.set_ylim(*MARCO_EUROPA[1])
    grafico.set_title(titulo)
    grafico.set_axis_off()
    figura.tight_layout()
    return grafico


def dibujar_zonas(fondo, periodos, pedir_imagen, titulo):
    """Pinta las zonas inundables de un municipio encima de sus secciones.

    pedir_imagen: función que da el PNG de un periodo, con (periodo, marco, proyeccion, ancho,
                  alto)
    """
    figura, grafico = plt.subplots(figsize=(8, 7))
    proyeccion = CANARIAS if fondo.total_bounds[3] < 30 else PENINSULA
    fondo = fondo.to_crs(proyeccion)
    fondo.plot(ax=grafico, color="#f2f2f2")

    oeste, sur, este, norte = marco = fondo.total_bounds
    escala = 2000 / max(este - oeste, norte - sur)   # puntos por metro
    tamano = round((este - oeste) * escala), round((norte - sur) * escala)
    periodos = sorted(periodos, reverse=True)        # las más grandes, debajo
    azules = plt.get_cmap("Blues")
    leyenda = []
    for i, periodo in enumerate(periodos):
        color = azules(0.3 + 0.6 * i / max(len(periodos) - 1, 1))
        png = plt.imread(BytesIO(pedir_imagen(periodo, marco, proyeccion, *tamano)))
        # Cada mapa viene de un color: se cambia por el nuestro y se deja su transparencia
        imagen = np.full(png.shape, color)
        imagen[..., 3] = png[..., 3]
        grafico.imshow(imagen, extent=(oeste, este, sur, norte), zorder=2)
        leyenda.insert(0, Patch(color=color, label=f"{periodo} años"))

    # Lo que cae fuera del municipio se tapa de blanco
    fuera = box(*marco).buffer(10 / escala).difference(fondo.make_valid().union_all())
    fondo.head(1).set_geometry([fuera], crs=proyeccion).plot(ax=grafico, color="white", zorder=3)
    fondo.boundary.plot(ax=grafico, color="gray", linewidth=0.3, zorder=4)
    grafico.legend(title="Cada cuántos años,\nde media", handles=leyenda, frameon=False,
                   loc="upper left", bbox_to_anchor=(1, 1))
    grafico.set_title(titulo)
    grafico.set_axis_off()
    figura.tight_layout()
    return grafico


def _acercar_canarias(mapa, grafico):
    """Pone Canarias, en un recuadro, debajo de la península. Las distancias no cambian."""
    son_canarias = mapa.geometry.bounds["maxy"] < 30   # latitud
    if son_canarias.all():
        return mapa.to_crs(CANARIAS)
    resto = mapa.to_crs(PENINSULA)
    if not son_canarias.any():
        return resto
    islas = mapa[son_canarias].to_crs(CANARIAS)
    oeste, sur, _, _ = resto[~son_canarias].total_bounds
    x, y, x2, y2 = islas.total_bounds
    margen = 25_000
    ancho, alto = x2 - x + 2 * margen, y2 - y + 2 * margen
    esquina = oeste, sur - alto + 4 * margen
    resto.loc[son_canarias, "geometry"] = islas.translate(esquina[0] + margen - x,
                                                          esquina[1] + margen - y)
    grafico.add_patch(Rectangle(esquina, ancho, alto, fill=False, edgecolor="gray", linewidth=0.8))
    return resto
