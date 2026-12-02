"""Extracción página por página: texto en Markdown, figuras, tablas e imágenes de páginas visuales.

Usa el análisis de diseño de PyMuPDF (pymupdf4llm), que reconoce títulos, párrafos, tablas,
figuras, pies de figura y los encabezados/pies de página repetidos (que se descartan).

Se procesa por tandas de páginas para mostrar el avance y poder cancelar. Como el nivel de cada
título (#, ##, ###) depende del tamaño de letra en TODO el documento, los niveles se corrigen al
final con los tamaños de todas las tandas.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pymupdf

from . import ocr
from .diagnostico import Diagnostico

LOTE_PAGINAS = 8
DPI_FIGURAS = 150
DPI_PAGINAS = 130
MIN_AREA_FIGURA = 0.01  # fracción de la página
MIN_LADO_FIGURA = 30  # puntos (~1 cm)
AREA_PAGINA_COMPLETA = 0.6  # una figura más grande que esto se guarda como imagen de página
CLASES_TITULO = ("title", "section-header")


class Cancelado(Exception):
    pass


@dataclass
class Figura:
    archivo: str
    pagina: int
    pie: str
    ancho: int
    alto: int


@dataclass
class Tabla:
    archivo: str  # sin extensión: se guarda como .csv y como hoja del Excel
    pagina: int
    titulo: str
    filas: list[list[str]]


@dataclass
class PaginaExtraida:
    numero: int
    etiqueta: str
    texto: str
    figuras: list[Figura] = field(default_factory=list)
    tablas: list[Tabla] = field(default_factory=list)
    imagen_pagina: str | None = None
    motivo_imagen: str = ""
    ocr: bool = False
    aviso: str = ""
    # Ediciones pendientes sobre el texto crudo: (posición, prioridad, caracteres a reemplazar, texto nuevo)
    _ediciones: list[tuple[int, int, int, str]] = field(default_factory=list, repr=False)
    # Títulos: (posición en el texto, tamaño de letra)
    _titulos: list[tuple[int, int]] = field(default_factory=list, repr=False)


@dataclass
class OpcionesExtraccion:
    ocr: bool = True
    calidad_ocr: str = "rapido"
    extraer_imagenes: bool = True
    paginas_como_imagen: bool = True
    exportar_tablas: bool = True


Progreso = Callable[[int, int, str], None]


_TEXTO_EN_FIGURA = re.compile(r"<!-- Start of picture text -->(.*?)<!-- End of picture text -->", re.S)


def _texto_figura(m: re.Match) -> str:
    lineas = [l.strip() for l in re.split(r"<br\s*/?>|\n", m.group(1)) if l.strip()]
    if not lineas:
        return ""
    return "*[Texto dentro de la figura]*\n" + "\n".join(f"> {l}" for l in lineas) + "\n"


def _limpiar(texto: str) -> str:
    texto = _TEXTO_EN_FIGURA.sub(_texto_figura, texto)
    lineas = [l.rstrip() for l in texto.replace("\r", "").split("\n")]
    texto = "\n".join(lineas)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def _texto_plano(t: str) -> str:
    t = re.sub(r"[*_`#>]+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:160]


def tabla_markdown_a_filas(md: str) -> list[list[str]]:
    filas = []
    for linea in md.strip().splitlines():
        l = linea.strip()
        if not (l.startswith("|") and l.endswith("|") and len(l) > 1):
            continue
        l = l.replace("\\|", "\x00")
        celdas = [c.strip().replace("\x00", "|") for c in l[1:-1].split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in celdas if c) and any(celdas):
            continue  # fila separadora |---|---|
        celdas = [re.sub(r"<br\s*/?>", " ", c).replace("**", "").strip() for c in celdas]
        filas.append(celdas)
    return filas


def _pie_cercano(caja: dict, captions: list[dict], texto: str, abajo_primero: bool) -> str:
    """Busca el pie de figura/tabla más cercano verticalmente a la caja."""
    x0, y0, x1, y1 = caja["bbox"]
    mejor, distancia = "", 1e9
    for c in captions:
        cx0, cy0, cx1, cy1 = c["bbox"]
        if cx1 < x0 or cx0 > x1:  # no se solapan horizontalmente
            continue
        if cy0 >= y1:
            d = cy0 - y1 + (0 if abajo_primero else 5)
        elif cy1 <= y0:
            d = y0 - cy1 + (5 if abajo_primero else 0)
        else:
            continue
        if d < distancia and d < 72:
            distancia = d
            mejor = texto[c["pos"][0]:c["pos"][1]]
    return _texto_plano(mejor)


def _parsear(doc: pymupdf.Document, indices: list[int], idioma_ocr: str | None):
    """Analiza unas páginas. Devuelve (chunks, tamaños de letra de los títulos por (página, caja))."""
    try:
        from pymupdf4llm.helpers import document_layout as dl
        from pymupdf4llm.ocr import OCRMode
    except ImportError:  # otra versión de la librería: usar la interfaz pública
        import pymupdf4llm

        chunks = pymupdf4llm.to_markdown(
            doc, pages=indices, page_chunks=True, header=False, footer=False, force_text=True,
            use_ocr=idioma_ocr is not None, ocr_language=idioma_ocr or "eng", ocr_dpi=300,
        )
        return chunks, {}

    parsed = dl.parse_document(
        doc,
        pages=indices,
        force_text=True,
        use_ocr=OCRMode.SELECT_KEEP_OLD if idioma_ocr else OCRMode.NEVER,
        ocr_language=idioma_ocr or "eng",
        ocr_dpi=300,
    )
    tamanos = {}
    for pl in parsed.pages:
        for j, box in enumerate(pl.boxes):
            if box.boxclass in CLASES_TITULO:
                tamanos[(pl.page_number, j)] = int(getattr(box, "max_fontsize", 0) or 0)
    chunks = parsed.to_markdown(header=False, footer=False, page_chunks=True)
    return chunks, tamanos


def _chunk_simple(doc: pymupdf.Document, i: int, error: Exception) -> dict:
    """Plan B si el análisis de diseño falla en una página: texto plano."""
    return {
        "metadata": {"page_number": i + 1},
        "text": doc[i].get_text("text"),
        "page_boxes": [],
        "aviso": f"Se extrajo como texto simple ({type(error).__name__}).",
    }


def _procesar_lote(doc, indices, idioma_ocr):
    try:
        return _parsear(doc, indices, idioma_ocr)
    except Exception:
        chunks, tamanos = [], {}
        for i in indices:
            try:
                c, t = _parsear(doc, [i], idioma_ocr)
                chunks.extend(c)
                tamanos.update(t)
            except Exception as e:  # noqa: BLE001
                chunks.append(_chunk_simple(doc, i, e))
        return chunks, tamanos


def _niveles(tamanos: set[int]) -> dict[int, int]:
    """Igual que pymupdf4llm: los 6 tamaños mayores son #, ##, ... y el resto ######."""
    orden = sorted(tamanos, reverse=True)[:6]
    return {t: orden.index(t) + 1 for t in orden}


def _aplicar_ediciones(pag: PaginaExtraida, crudo: str, niveles: dict[int, int]) -> str:
    ediciones = list(pag._ediciones)
    for pos, tamano in pag._titulos:
        m = re.match(r"#+", crudo[pos:])
        if m:
            ediciones.append((pos, 1, len(m.group()), "#" * niveles.get(tamano, 6)))
    texto = crudo
    # de atrás hacia adelante para no mover las posiciones; si coinciden, primero el reemplazo
    for pos, _prio, largo, nuevo in sorted(ediciones, key=lambda e: (e[0], e[1]), reverse=True):
        texto = texto[:pos] + nuevo + texto[pos + largo:]
    return texto


def extraer(
    diag: Diagnostico,
    carpeta: Path,
    opciones: OpcionesExtraccion,
    progreso: Progreso | None = None,
    cancelar: Callable[[], bool] | None = None,
) -> list[PaginaExtraida]:
    dir_img = carpeta / "imagenes"
    dir_pag = carpeta / "paginas"
    idioma_ocr = ocr.activar(opciones.calidad_ocr) if opciones.ocr else None
    vistos: set[str] = set()  # hashes de imágenes ya guardadas (para no repetir logos)
    paginas: list[PaginaExtraida] = []
    crudos: list[str] = []
    tamanos_titulos: set[int] = set()

    doc = pymupdf.open(diag.ruta)
    try:
        total = doc.page_count
        for inicio in range(0, total, LOTE_PAGINAS):
            if cancelar and cancelar():
                raise Cancelado()
            indices = list(range(inicio, min(total, inicio + LOTE_PAGINAS)))
            hay_escaneadas = any(diag.info_paginas[i].tipo == "escaneada" for i in indices)
            ocr_lote = idioma_ocr if hay_escaneadas else None
            if progreso:
                msg = "Leyendo con OCR" if ocr_lote else "Extrayendo texto"
                progreso(inicio, total, f"{msg}: páginas {indices[0] + 1}–{indices[-1] + 1} de {total}")
            chunks, tamanos = _procesar_lote(doc, indices, ocr_lote)
            for chunk in chunks:
                numero = chunk["metadata"]["page_number"]
                info = diag.info_paginas[numero - 1]
                page = doc[numero - 1]
                texto = chunk["text"] or ""
                cajas = chunk.get("page_boxes") or []
                captions = [c for c in cajas if c["class"] == "caption"]
                area_pagina = abs(page.rect) or 1
                pag = PaginaExtraida(
                    numero=numero,
                    etiqueta=info.etiqueta,
                    texto="",
                    ocr=bool(ocr_lote) and info.tipo == "escaneada",
                    aviso=chunk.get("aviso", ""),
                )
                visual = info.tipo in ("escaneada", "visual") or info.ocr_previo

                for caja in cajas:
                    clase = caja["class"]
                    if clase in CLASES_TITULO:
                        tamano = tamanos.get((numero, caja["index"]))
                        if tamano:
                            pag._titulos.append((caja["pos"][0], tamano))
                            tamanos_titulos.add(tamano)
                    elif clase == "picture" and opciones.extraer_imagenes:
                        r = pymupdf.Rect(caja["bbox"]) & page.rect
                        if r.is_empty or abs(r) < MIN_AREA_FIGURA * area_pagina or min(r.width, r.height) < MIN_LADO_FIGURA:
                            continue
                        if abs(r) >= AREA_PAGINA_COMPLETA * area_pagina:
                            visual = True
                            continue
                        pix = page.get_pixmap(clip=r, dpi=DPI_FIGURAS)
                        datos = pix.tobytes("png")
                        h = hashlib.sha1(datos).hexdigest()
                        if h in vistos:
                            continue  # imagen repetida (logo, sello): ya se guardó antes
                        vistos.add(h)
                        nombre = f"p{numero:03d}_{len(pag.figuras) + 1:02d}.png"
                        dir_img.mkdir(parents=True, exist_ok=True)
                        (dir_img / nombre).write_bytes(datos)
                        pie = _pie_cercano(caja, captions, texto, abajo_primero=True)
                        pag.figuras.append(Figura(nombre, numero, pie, pix.width, pix.height))
                        descripcion = f"Imagen {nombre}" + (f" — {pie}" if pie else "")
                        pag._ediciones.append((caja["pos"][0], 0, 0, f"\n\n![{descripcion}](imagenes/{nombre})\n\n"))
                    elif clase == "table" and opciones.exportar_tablas:
                        filas = tabla_markdown_a_filas(texto[caja["pos"][0]:caja["pos"][1]])
                        if len(filas) >= 2:
                            nombre = f"p{numero:03d}_tabla{len(pag.tablas) + 1:02d}"
                            titulo = _pie_cercano(caja, captions, texto, abajo_primero=False)
                            pag.tablas.append(Tabla(nombre, numero, titulo, filas))
                            pag._ediciones.append((caja["pos"][0], 0, 0, f"\n\n<!-- tabla {nombre}.csv -->\n"))

                if visual and opciones.paginas_como_imagen:
                    nombre = f"p{numero:03d}.jpg"
                    dir_pag.mkdir(parents=True, exist_ok=True)
                    pix = page.get_pixmap(dpi=DPI_PAGINAS)
                    (dir_pag / nombre).write_bytes(pix.tobytes("jpg", jpg_quality=80))
                    pag.imagen_pagina = nombre
                    escaneada = info.tipo == "escaneada" or info.ocr_previo
                    pag.motivo_imagen = "página escaneada" if escaneada else "página con contenido visual"

                paginas.append(pag)
                crudos.append(texto)

        niveles = _niveles(tamanos_titulos)
        for pag, crudo in zip(paginas, crudos):
            pag.texto = _limpiar(_aplicar_ediciones(pag, crudo, niveles))
            pag._ediciones.clear()
            pag._titulos.clear()
            if diag.info_paginas[pag.numero - 1].tipo == "escaneada" and not pag.texto:
                pag.aviso = pag.aviso or "Página escaneada sin OCR: el texto no está disponible, solo la imagen."
        if progreso:
            progreso(total, total, "Texto extraído")
        return paginas
    finally:
        doc.close()
