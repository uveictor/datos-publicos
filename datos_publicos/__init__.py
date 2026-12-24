"""Acceso sencillo a datos públicos."""
from .agregador import Agregador
from .auditoria import auditar
from .banco_espana import BancoEspana
from .comun.fuente import poner_fuente
from .estudio import Estudio
from .eurostat import Eurostat
from .ine import INE
from .inundaciones import Inundaciones
from .mapas import Mapas
from .ministerio_vivienda import MinisterioVivienda
from .ponderar import media_ponderada
from .seguridad_social import SeguridadSocial
from .sepe import SEPE
from .temas import Temas

__all__ = ["INE", "SEPE", "Agregador", "BancoEspana", "Estudio", "Eurostat", "Inundaciones",
           "Mapas", "MinisterioVivienda", "SeguridadSocial", "Temas", "auditar", "media_ponderada",
           "poner_fuente"]
