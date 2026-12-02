"""Genera PDFs de prueba sintéticos (en español) para las pruebas automáticas.

Uso:  python tests/crear_pdfs_prueba.py CARPETA_DESTINO

Crea:
- informe_largo.pdf : ~140 páginas de texto corrido con encabezado y pie repetidos,
                      índice (marcadores), una tabla, una imagen y una gráfica vectorial.
- escaneado.pdf     : 3 páginas que son solo imágenes de texto (simula un escaneo).
- corto.pdf         : 4 páginas de texto digital.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import pymupdf

ANCHO, ALTO = pymupdf.paper_size("a4")
MARGEN = 60

_SUJETOS = [
    "La demanda de energía eléctrica", "El consumo residencial", "La capacidad instalada",
    "El sector industrial", "La generación hidráulica", "La transmisión regional",
    "El mercado mayorista", "La eficiencia energética", "El costo marginal",
    "La regulación vigente", "El operador del sistema", "La inversión privada",
]
_VERBOS = [
    "aumentó", "se mantuvo estable", "disminuyó levemente", "mostró una tendencia creciente",
    "presentó variaciones", "superó lo previsto", "quedó por debajo de la meta",
]
_COMPLEMENTOS = [
    "durante el periodo analizado", "en comparación con el año anterior",
    "según los datos del operador", "en las zonas no interconectadas",
    "por efecto del fenómeno climático", "a pesar de las restricciones de red",
    "gracias a los nuevos proyectos", "en la mayoría de los departamentos",
]


def _parrafo(rng: random.Random, n_frases: int = 5) -> str:
    frases = []
    for _ in range(n_frases):
        cifra = f"{rng.uniform(0.5, 99.9):.1f}".replace(".", ",")
        frases.append(
            f"{rng.choice(_SUJETOS)} {rng.choice(_VERBOS)} un {cifra} % "
            f"{rng.choice(_COMPLEMENTOS)}."
        )
    return " ".join(frases)


def _encabezado_pie(page: pymupdf.Page, numero: int, total: int) -> None:
    page.insert_text((MARGEN, 35), "Informe Anual de Energía 2025 — Documento de prueba",
                     fontsize=8, color=(0.4, 0.4, 0.4))
    page.insert_text((ANCHO / 2 - 30, ALTO - 25), f"Página {numero} de {total}",
                     fontsize=8, color=(0.4, 0.4, 0.4))


def _imagen_png() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 400, 250), False)
    for x in range(400):
        for y in range(250):
            pix.set_pixel(x, y, ((x * 255) // 400, (y * 255) // 250, 150))
    return pix.tobytes("png")


def _grafica_vectorial(page: pymupdf.Page, rng: random.Random) -> None:
    rect = pymupdf.Rect(MARGEN, 160, ANCHO - MARGEN, 520)
    shape = page.new_shape()
    shape.draw_rect(rect)
    shape.finish(color=(0, 0, 0), width=0.8)
    n = 24
    ancho_barra = rect.width / (n * 1.5)
    for i in range(n):
        alto = rng.uniform(0.1, 0.9) * rect.height
        x0 = rect.x0 + 10 + i * ancho_barra * 1.5
        shape.draw_rect(pymupdf.Rect(x0, rect.y1 - alto, x0 + ancho_barra, rect.y1))
        shape.finish(fill=(0.2, 0.4, 0.8), color=None)
    for i in range(6):
        y = rect.y1 - i * rect.height / 5
        shape.draw_line((rect.x0, y), (rect.x1, y))
        shape.finish(color=(0.8, 0.8, 0.8), width=0.3)
    shape.commit()
    page.insert_text((MARGEN, 540), "Figura 3. Demanda mensual de energía (GWh), 2024–2025.",
                     fontsize=9)


def _tabla(page: pymupdf.Page, y0: float) -> float:
    filas = [
        ["Región", "Demanda (GWh)", "Variación %", "Usuarios"],
        ["Caribe", "18.540", "3,2", "2.410.300"],
        ["Centro", "22.110", "2,1", "3.905.120"],
        ["Pacífico", "6.870", "4,5", "1.120.880"],
        ["Oriente", "9.430", "1,8", "1.650.040"],
        ["Total", "56.950", "2,7", "9.086.340"],
    ]
    ancho_col = (ANCHO - 2 * MARGEN) / 4
    alto_fila = 20
    for i, fila in enumerate(filas):
        for j, celda in enumerate(fila):
            r = pymupdf.Rect(MARGEN + j * ancho_col, y0 + i * alto_fila,
                             MARGEN + (j + 1) * ancho_col, y0 + (i + 1) * alto_fila)
            page.draw_rect(r, color=(0, 0, 0), width=0.5)
            page.insert_textbox(r + (4, 4, -4, 0), celda, fontsize=9,
                                fontname="hebo" if i == 0 else "helv")
    return y0 + len(filas) * alto_fila + 20


def _escribir_parrafos(page: pymupdf.Page, rng: random.Random, y: float) -> None:
    caja = pymupdf.Rect(MARGEN, y, ANCHO - MARGEN, ALTO - 60)
    texto = "\n\n".join(_parrafo(rng) for _ in range(4))
    page.insert_textbox(caja, texto, fontsize=10.5, fontname="helv", align=pymupdf.TEXT_ALIGN_JUSTIFY)


def crear_informe_largo(destino: Path, capitulos: int = 10, paginas_por_capitulo: int = 14) -> Path:
    rng = random.Random(42)
    doc = pymupdf.open()
    total = capitulos * paginas_por_capitulo
    toc = []
    numero = 0
    for c in range(1, capitulos + 1):
        for p in range(paginas_por_capitulo):
            numero += 1
            page = doc.new_page(width=ANCHO, height=ALTO)
            _encabezado_pie(page, numero, total)
            y = 80
            if p == 0:
                titulo = f"Capítulo {c}. Análisis del sector, parte {c}"
                page.insert_text((MARGEN, y + 20), titulo, fontsize=18, fontname="hebo")
                toc.append([1, titulo, numero])
                y += 50
            if p == 5:
                sub = f"{c}.1 Resultados regionales"
                page.insert_text((MARGEN, y + 14), sub, fontsize=13, fontname="hebo")
                toc.append([2, sub, numero])
                y += 30
            if c == 2 and p == 3:
                page.insert_text((MARGEN, y + 10), "Tabla 1. Demanda por región, 2025.", fontsize=9)
                y = _tabla(page, y + 20)
            if c == 3 and p == 2:
                page.insert_image(pymupdf.Rect(MARGEN, y, MARGEN + 320, y + 200), stream=_imagen_png())
                page.insert_text((MARGEN, y + 215), "Figura 1. Mapa de calor ilustrativo.", fontsize=9)
                y += 235
            if c == 4 and p == 6:
                _grafica_vectorial(page, rng)
                y = 560
            _escribir_parrafos(page, rng, y)
    doc.set_toc(toc)
    doc.set_metadata({"title": "Informe Anual de Energía 2025 (prueba)", "author": "DesarmaPDF"})
    ruta = destino / "informe_largo.pdf"
    doc.save(ruta, garbage=3, deflate=True)
    return ruta


def crear_corto(destino: Path) -> Path:
    rng = random.Random(7)
    doc = pymupdf.open()
    for n in range(1, 5):
        page = doc.new_page(width=ANCHO, height=ALTO)
        if n == 1:
            page.insert_text((MARGEN, 100), "Nota técnica breve", fontsize=18, fontname="hebo")
        _escribir_parrafos(page, rng, 130)
    ruta = destino / "corto.pdf"
    doc.save(ruta, garbage=3, deflate=True)
    return ruta


def crear_escaneado(destino: Path) -> Path:
    """Páginas con texto renderizado como imagen (sin capa de texto)."""
    rng = random.Random(3)
    fuente = pymupdf.open()
    for n in range(1, 4):
        page = fuente.new_page(width=ANCHO, height=ALTO)
        page.insert_text((MARGEN, 100), f"Acta de reunión número {n}", fontsize=18, fontname="hebo")
        _escribir_parrafos(page, rng, 130)
    doc = pymupdf.open()
    for page in fuente:
        pix = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
        nueva = doc.new_page(width=ANCHO, height=ALTO)
        nueva.insert_image(nueva.rect, stream=pix.tobytes("png"))
    ruta = destino / "escaneado.pdf"
    doc.save(ruta, garbage=3, deflate=True)
    return ruta


def crear_todos(destino: Path) -> dict[str, Path]:
    destino.mkdir(parents=True, exist_ok=True)
    return {
        "informe_largo": crear_informe_largo(destino),
        "corto": crear_corto(destino),
        "escaneado": crear_escaneado(destino),
    }


if __name__ == "__main__":
    carpeta = Path(sys.argv[1] if len(sys.argv) > 1 else "pdfs_prueba")
    for nombre, ruta in crear_todos(carpeta).items():
        print(f"{nombre}: {ruta} ({ruta.stat().st_size / 1024:.0f} KB)")
