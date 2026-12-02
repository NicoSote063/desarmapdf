"""Datos de idioma para el OCR.

PyMuPDF ya trae el motor Tesseract por dentro; solo necesita los archivos de idioma
(*.traineddata). El programa los descarga una vez desde el repositorio oficial de Tesseract.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import urllib.request
from pathlib import Path
from typing import Callable

from .rutas import carpeta_ocr_alternativa, carpeta_usuario, ruta_ascii

IDIOMAS = ("spa", "eng")  # español + inglés (cifras, siglas y términos técnicos)

CALIDADES = {
    "rapido": {
        "nombre": "Rápido (≈3 s por página)",
        "url": "https://github.com/tesseract-ocr/tessdata_fast/raw/main/{idioma}.traineddata",
        "mb_aprox": 6,
    },
    "preciso": {
        "nombre": "Preciso (≈9 s por página, mejor con cifras)",
        "url": "https://github.com/tesseract-ocr/tessdata_best/raw/main/{idioma}.traineddata",
        "mb_aprox": 29,
    },
}


def carpeta_idiomas(calidad: str) -> Path:
    carpeta = carpeta_usuario() / f"tessdata_{calidad}"
    if not ruta_ascii(carpeta).isascii():
        carpeta = carpeta_ocr_alternativa() / f"tessdata_{calidad}"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def idiomas_instalados(calidad: str) -> list[str]:
    carpeta = carpeta_idiomas(calidad)
    return [i for i in IDIOMAS if (carpeta / f"{i}.traineddata").is_file()]


def hay_datos(calidad: str) -> bool:
    return "spa" in idiomas_instalados(calidad)


def descargar_idiomas(calidad: str, progreso: Callable[[str], None] | None = None, timeout: float = 60) -> None:
    """Descarga los idiomas que falten. Lanza una excepción si no hay conexión."""
    carpeta = carpeta_idiomas(calidad)
    for idioma in IDIOMAS:
        destino = carpeta / f"{idioma}.traineddata"
        if destino.is_file():
            continue
        if progreso:
            progreso(f"Descargando datos de OCR: {idioma}…")
        url = CALIDADES[calidad]["url"].format(idioma=idioma)
        peticion = urllib.request.Request(url, headers={"User-Agent": "DesarmaPDF"})
        with urllib.request.urlopen(peticion, timeout=timeout) as resp, tempfile.NamedTemporaryFile(
            delete=False, dir=carpeta, suffix=".tmp"
        ) as tmp:
            shutil.copyfileobj(resp, tmp)
        Path(tmp.name).replace(destino)


def activar(calidad: str) -> str | None:
    """Prepara Tesseract para usar los datos de esta calidad. Devuelve el idioma ('spa+eng') o None."""
    idiomas = idiomas_instalados(calidad)
    if "spa" not in idiomas:
        return None
    os.environ["TESSDATA_PREFIX"] = ruta_ascii(carpeta_idiomas(calidad))
    return "+".join(idiomas)
