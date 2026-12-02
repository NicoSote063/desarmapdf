"""Dibuja el ícono del programa y lo guarda como desarmapdf/datos/icono.ico (y icono.png).

No necesita Pillow: dibuja con PyMuPDF y arma el .ico con imágenes PNG dentro.
Uso:  python scripts/crear_icono.py
"""

from __future__ import annotations

import struct
from pathlib import Path

import pymupdf

DESTINO = Path(__file__).resolve().parent.parent / "desarmapdf" / "datos"
TAMANOS = (16, 24, 32, 48, 64, 128, 256)


def dibujar() -> pymupdf.Document:
    doc = pymupdf.open()
    page = doc.new_page(width=256, height=256)
    s = page.new_shape()
    # Fondo redondeado azul
    s.draw_rect(pymupdf.Rect(8, 8, 248, 248), radius=0.18)
    s.finish(fill=(0.11, 0.37, 0.66), color=None)
    # Hoja principal (algo inclinada hacia la izquierda: el PDF "desarmándose")
    hoja = pymupdf.Rect(58, 44, 168, 186)
    s.draw_rect(hoja, radius=0.06)
    s.finish(fill=(1, 1, 1), color=None)
    for i in range(5):
        y = 76 + i * 20
        s.draw_line((74, y), (152 - (30 if i == 4 else 0), y))
        s.finish(color=(0.11, 0.37, 0.66), width=7, lineCap=1)
    # Piezas que salen: texto, imagen y tabla
    piezas = [
        (pymupdf.Rect(180, 52, 226, 92), (0.98, 0.76, 0.22)),
        (pymupdf.Rect(180, 104, 226, 144), (0.36, 0.78, 0.47)),
        (pymupdf.Rect(180, 156, 226, 196), (0.94, 0.33, 0.31)),
    ]
    for r, color in piezas:
        s.draw_rect(r, radius=0.2)
        s.finish(fill=color, color=None)
    # Etiqueta PDF
    s.draw_rect(pymupdf.Rect(40, 192, 150, 226), radius=0.25)
    s.finish(fill=(0.94, 0.33, 0.31), color=None)
    s.commit()
    page.insert_text((63, 218), "PDF", fontsize=26, fontname="hebo", color=(1, 1, 1))
    return doc


def png(doc: pymupdf.Document, tam: int) -> bytes:
    pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(tam / 256, tam / 256), alpha=True)
    return pix.tobytes("png")


def ico(imagenes: list[tuple[int, bytes]]) -> bytes:
    cabecera = struct.pack("<HHH", 0, 1, len(imagenes))
    entradas, datos = b"", b""
    desplazamiento = 6 + 16 * len(imagenes)
    for tam, contenido in imagenes:
        lado = 0 if tam >= 256 else tam
        entradas += struct.pack("<BBBBHHII", lado, lado, 0, 0, 1, 32, len(contenido), desplazamiento + len(datos))
        datos += contenido
    return cabecera + entradas + datos


if __name__ == "__main__":
    doc = dibujar()
    DESTINO.mkdir(parents=True, exist_ok=True)
    (DESTINO / "icono.ico").write_bytes(ico([(t, png(doc, t)) for t in TAMANOS]))
    (DESTINO / "icono.png").write_bytes(png(doc, 256))
    print("Ícono creado en", DESTINO)
