"""Lee un ZIP de internet descargando solo la parte que hace falta.

Los microdatos vienen en ZIP enormes, con los mismos datos en seis formatos.
Así se baja solo uno.
"""
import io
import zipfile

BLOQUE = 1024 * 1024


def abrir_zip(url, sesion):
    """Un ZipFile normal, pero que lee de una dirección."""
    return zipfile.ZipFile(io.BufferedReader(_FicheroRemoto(url, sesion), BLOQUE))


class _FicheroRemoto(io.RawIOBase):
    """Un fichero de internet que se puede leer a trozos y en cualquier orden."""

    def __init__(self, url, sesion):
        self.url = url
        self.sesion = sesion
        self.posicion = 0
        # 'bytes 0-0/223130857': detrás de la barra va el tamaño total
        self.tamanyo = int(self._pedir(0, 0).headers["Content-Range"].split("/")[1])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.posicion

    def seek(self, salto, desde=io.SEEK_SET):
        inicio = {io.SEEK_SET: 0, io.SEEK_CUR: self.posicion, io.SEEK_END: self.tamanyo}
        self.posicion = inicio[desde] + salto
        return self.posicion

    def readinto(self, destino):
        if self.posicion >= self.tamanyo:
            return 0
        fin = min(self.posicion + len(destino), self.tamanyo) - 1
        trozo = self._pedir(self.posicion, fin).content
        destino[:len(trozo)] = trozo
        self.posicion += len(trozo)
        return len(trozo)

    def _pedir(self, inicio, fin):
        respuesta = self.sesion.get(self.url, timeout=90,
                                    headers={"Range": f"bytes={inicio}-{fin}"})
        respuesta.raise_for_status()
        if respuesta.status_code != 206:
            raise OSError(f"El servidor no deja descargar por partes: {self.url}")
        return respuesta
