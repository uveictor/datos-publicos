"""El paro o los contratos por municipio. Se usa igual que una tabla del INE."""
from datetime import date

import pandas as pd

from ..comun.http import NoEncontrado
from ..comun.tabla_local import TablaLocal
from .api import PRIMER_ANYO, direccion

NOMBRES = {"paro": "Paro registrado por municipios", "contratos": "Contratos por municipios"}
UNIDADES = {"paro": "Personas", "contratos": "Contratos"}
TERRITORIOS = {"Código de CA": ("Comunidad", 2), "Codigo Provincia": ("Provincia", 2),
               "Codigo Municipio": ("Municipio", 5)}
OCULTO = "<5"   # así tapa el SEPE las cifras tan pequeñas que señalarían a alguien

# Qué es cada columna con cifras
SECTORES = ["Agricultura", "Industria", "Construcción", "Servicios"]
SEXOS = {"hombre": "Hombres", "mujer": "Mujeres"}
EDADES = {"< 25": "Menores de 25", "25 -45": "De 25 a 44", ">=45": "De 45 o más"}
TIPOS = {"iniciales indefinidos": "Indefinido", "iniciales temporales": "Temporal",
         "convertidos en indefinidos": "Convertido en indefinido"}
PARO = {
    "total Paro Registrado": ("Total", "Total", "Total"),
    **{f"Paro {sexo} edad {edad}": (SEXOS[sexo], EDADES[edad], "Total")
       for sexo in SEXOS for edad in EDADES},
    **{f"Paro {sector}": ("Total", "Total", sector) for sector in SECTORES},
    "Paro Sin empleo Anterior": ("Total", "Total", "Sin empleo anterior")}
CONTRATOS = {
    "Total Contratos": ("Total", "Total", "Total"),
    **{f"Contratos {tipo} {sexo.lower()}": (sexo, TIPOS[tipo], "Total")
       for sexo in SEXOS.values() for tipo in TIPOS},
    **{f"Contratos {sector}": ("Total", "Total", sector) for sector in SECTORES}}
CIFRAS = {"paro": (["Sexo", "Edad", "Sector"], PARO),
          "contratos": (["Sexo", "Tipo de contrato", "Sector"], CONTRATOS)}


class Tabla(TablaLocal):
    siglas = "SEPE"
    frecuencia = "mensual"

    def __init__(self, id, api):
        super().__init__()
        self.id, self.nombre, self.api = id, NOMBRES[id], api
        self._ultimo = None

    def __repr__(self):
        return f"Tabla {self.id} del SEPE: {self.nombre}"

    def datos(self, filtros=None, ultimos=None, desde=None, hasta=None, refrescar=False):
        """Los datos como DataFrame. Sin fechas, solo el último año: cada uno son 9 MB.

        filtros: {"Municipio": "Madrid", "Sexo": "Mujeres"}, con sus nombres o sus códigos
        ultimos: número de meses más recientes
        desde, hasta: "2020" o "2020-03". Hay desde 2006

        El SEPE no dice las cifras de 1 a 4. Van vacías, y con 'secreto' en True. Por eso la
        suma de los municipios se queda corta. Todos los años se piden con desde="2006".
        """
        if not (ultimos or desde or hasta):
            desde = self._ultimo_anyo()
        return super().datos(filtros, ultimos, desde, hasta, refrescar)

    def origen(self):
        """Fuente, dirección y fecha de consulta, para citar los datos."""
        return {"fuente": "Servicio Público de Empleo Estatal (www.sepe.es)", "tipo": "tabla",
                "id": self.id, "nombre": self.nombre,
                "url": direccion(self.id, self._ultimo_anyo()),
                "consultado": date.today().isoformat()}

    def _leer(self, desde=None, hasta=None, refrescar=False):
        ultimo = self._ultimo_anyo()
        ultimo = min(ultimo, int(str(hasta)[:4])) if hasta else ultimo
        primero = max(PRIMER_ANYO, int(str(desde)[:4])) if desde else PRIMER_ANYO
        for anyo in range(ultimo, primero - 1, -1):
            yield ordenar(self.api.anyo(self.id, anyo, refrescar), self.id)

    def _ultimo_anyo(self):
        """El de hoy, o el anterior mientras no hayan salido los datos de enero."""
        if self._ultimo is None:
            anyo = date.today().year
            try:
                self.api.anyo(self.id, anyo)
                self._ultimo = anyo
            except NoEncontrado:
                self._ultimo = anyo - 1
        return self._ultimo


def ordenar(original, id):
    """De una columna por cifra a una fila por dato."""
    meses = original["Código mes"]   # 202611
    df = pd.DataFrame({"fecha": pd.to_datetime(meses, format="%Y%m"),
                       "periodo": meses.str[:4] + "M" + meses.str[4:]})
    for columna, (nombre, largo) in TERRITORIOS.items():
        titulo = "Comunidad Autónoma" if nombre == "Comunidad" else nombre
        df[nombre] = original[titulo].str.strip()
        # Los de algunos años vienen sin los ceros de delante
        df[f"{nombre}_codigo"] = original[columna].str.zfill(largo)

    variables, cifras = CIFRAS[id]
    partes = []
    for columna, valores in cifras.items():
        oculto = original[columna].str.strip() == OCULTO
        partes.append(df.assign(
            **dict(zip(variables, valores)),
            valor=pd.to_numeric(original[columna].mask(oculto)), unidad=UNIDADES[id],
            secreto=oculto))
    return pd.concat(partes, ignore_index=True)
