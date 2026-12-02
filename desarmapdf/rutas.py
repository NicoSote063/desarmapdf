"""Rutas del programa: datos del usuario, recursos empaquetados y rutas compatibles con Tesseract."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import NOMBRE


def carpeta_usuario() -> Path:
    """Carpeta donde el programa guarda datos propios (límites descargados, datos de OCR)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    carpeta = base / NOMBRE
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def recurso(relativa: str) -> Path:
    """Ruta a un archivo incluido con el programa (funciona también dentro del .exe)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "desarmapdf" / relativa


def ruta_ascii(ruta: Path) -> str:
    """Devuelve una ruta sin tildes ni eñes, porque Tesseract no abre rutas con esos caracteres.

    En Windows usa el nombre corto 8.3 (p. ej. C:\\Users\\NICOLS~1\\...). Si no se puede,
    devuelve la ruta tal cual.
    """
    texto = str(ruta)
    if texto.isascii() or sys.platform != "win32":
        return texto
    try:
        import ctypes

        buffer = ctypes.create_unicode_buffer(32768)
        n = ctypes.windll.kernel32.GetShortPathNameW(texto, buffer, len(buffer))
        if n and buffer.value.isascii():
            return buffer.value
    except Exception:
        pass
    return texto


def carpeta_ocr_alternativa() -> Path:
    """Carpeta sin caracteres especiales para los datos de OCR si la normal no sirve."""
    base = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / NOMBRE
    base.mkdir(parents=True, exist_ok=True)
    return base
