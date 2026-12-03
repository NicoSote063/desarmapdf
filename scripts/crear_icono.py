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


def _rgb(hexa: str) -> tuple[float, float, float]:
    return tuple(int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))


# Insignia de Sotelo Industries (símbolo simplificado, como en el ícono de Cabina DC-9)
INSIGNIA = pymupdf.Rect(170, 170, 240, 240)
INSIGNIA_FONDO = _rgb("#0E1F4D")  # Abismo
TUERCA = _rgb("#EEF1FA")  # hexágono
NUCLEO = _rgb("#9DB7FF")  # Haz


def _insignia(s: pymupdf.Shape) -> None:
    """Hexágono con núcleo: sotelo-simbolo-simplificado.svg (200 x 220, centro 100,110, radio 96) a escala."""
    s.draw_rect(INSIGNIA, radius=0.26)
    s.finish(fill=INSIGNIA_FONDO, color=None)
    cx, cy = (INSIGNIA.x0 + INSIGNIA.x1) / 2, (INSIGNIA.y0 + INSIGNIA.y1) / 2
    k = INSIGNIA.height * 0.68 / 214  # el símbolo ocupa ~68 % de la insignia
    r, dx = 96 * k, 96 * k * 0.8660254
    puntos = [(cx, cy - r), (cx + dx, cy - r / 2), (cx + dx, cy + r / 2), (cx, cy + r), (cx - dx, cy + r / 2), (cx - dx, cy - r / 2)]
    s.draw_polyline(puntos + puntos[:2])  # repite el inicio para cerrar la esquina superior limpia
    s.finish(color=TUERCA, width=22 * k, closePath=False, lineJoin=0)
    s.draw_circle((cx, cy), 34 * k)
    s.finish(fill=NUCLEO, color=None)


def dibujar(con_insignia: bool = True) -> pymupdf.Document:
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
    # Piezas que salen: texto, imagen y tabla (más arriba, para dejar sitio a la insignia)
    piezas = [
        (pymupdf.Rect(182, 36, 226, 70), (0.98, 0.76, 0.22)),
        (pymupdf.Rect(182, 80, 226, 114), (0.36, 0.78, 0.47)),
        (pymupdf.Rect(182, 124, 226, 158), (0.94, 0.33, 0.31)),
    ]
    for r, color in piezas:
        s.draw_rect(r, radius=0.2)
        s.finish(fill=color, color=None)
    # Etiqueta PDF
    s.draw_rect(pymupdf.Rect(40, 192, 150, 226), radius=0.25)
    s.finish(fill=(0.94, 0.33, 0.31), color=None)
    if con_insignia:
        _insignia(s)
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
