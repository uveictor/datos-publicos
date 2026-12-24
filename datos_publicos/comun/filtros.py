"""Encontrar la variable o el valor que pide el usuario, sin exigir el nombre exacto."""
from .texto import normalizar, parecidos


def buscar_variable(nombre, variables):
    """El nombre tal como está en la fuente: 'ccaa' -> 'CCAA'"""
    for variable in variables:
        if normalizar(variable) == normalizar(nombre):
            return variable
    opciones = parecidos(nombre, variables) or variables
    raise ValueError(f"No existe la variable «{nombre}». Opciones: {', '.join(opciones[:20])}")


def buscar_valor(elegido, valores, variable):
    """La fila de 'valores' que se pide.

    Un número se busca como id. Un texto, como nombre y luego como código.
    """
    if not isinstance(elegido, str):
        encontrados = valores[valores["id"] == elegido]
    else:
        encontrados = valores[valores["nombre"].map(normalizar) == normalizar(elegido)]
        if encontrados.empty:
            encontrados = valores[valores["codigo"] == elegido]

    if len(encontrados) == 1:
        return encontrados.iloc[0]
    if encontrados.empty:
        nombres = list(valores["nombre"])
        opciones = parecidos(elegido, nombres) or nombres[:10]
        raise ValueError(f"«{variable}» no tiene el valor «{elegido}». "
                         f"Algunas opciones: {', '.join(opciones)}. "
                         f"Todas, con info(\"{variable}\").")
    opciones = ", ".join(f"{v.id} (código {v.codigo})" for v in encontrados.itertuples())
    raise ValueError(f"Hay varios valores llamados «{elegido}» en «{variable}». "
                     f"Usa el id del que quieras: {opciones}")


def en_lista(elegidos):
    """Permite escribir un solo valor sin corchetes."""
    return list(elegidos) if es_lista(elegidos) else [elegidos]


def es_lista(valor):
    """True para listas, tuplas, range() y columnas de un DataFrame."""
    return not isinstance(valor, str) and hasattr(valor, "__iter__")
