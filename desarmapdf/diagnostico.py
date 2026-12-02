"""Diagnóstico rápido de un PDF: tamaño, páginas y tipo de cada página (texto, escaneada, visual)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pymupdf

# Umbrales de clasificación
MIN_CARACTERES_TEXTO = 40  # menos que esto: la página "no tiene texto"
COBERTURA_ESCANEO = 0.5  # fracción de la página cubierta por imágenes para considerarla escaneada
MIN_DIBUJOS_GRAFICA = 40  # trazos vectoriales a partir de los cuales hay una gráfica o diagrama
COBERTURA_FIGURA = 0.12  # imagen grande dentro de una página con texto

_TEXTO_VISIBLE = pymupdf.mupdf.FZ_STEXT_STROKED | pymupdf.mupdf.FZ_STEXT_FILLED


@dataclass
class InfoPagina:
    numero: int  # 1, 2, 3... (numeración del visor de PDF)
    etiqueta: str  # numeración impresa, si el PDF la define (p. ej. "iv")
    caracteres: int
    palabras: int
    cobertura_imagen: float
    dibujos: int
    ocr_previo: bool  # el texto viene de un OCR hecho antes (texto invisible sobre imagen)
    tipo: str = "texto"  # texto | escaneada | visual | vacia

    @property
    def tiene_graficos(self) -> bool:
        return self.tipo == "visual" or self.dibujos >= MIN_DIBUJOS_GRAFICA or (
            self.tipo == "texto" and self.cobertura_imagen >= COBERTURA_FIGURA
        )


@dataclass
class Diagnostico:
    ruta: Path
    tamano_bytes: int
    paginas: int
    cifrado: bool
    titulo: str
    autor: str
    toc: list[list] = field(default_factory=list)  # [nivel, título, página]
    info_paginas: list[InfoPagina] = field(default_factory=list)
    caracteres_por_token: float = 3.6
    tokens_por_pagina_sin_texto: int = 1500
    palabras_por_pagina_sin_texto: int = 350

    @property
    def nombre(self) -> str:
        return self.ruta.name

    @property
    def tamano_mb(self) -> float:
        return self.tamano_bytes / (1024 * 1024)

    @property
    def escaneadas(self) -> list[int]:
        return [p.numero for p in self.info_paginas if p.tipo == "escaneada"]

    @property
    def con_graficos(self) -> list[int]:
        return [p.numero for p in self.info_paginas if p.tiene_graficos and p.tipo != "escaneada"]

    @property
    def con_ocr_previo(self) -> list[int]:
        return [p.numero for p in self.info_paginas if p.ocr_previo]

    @property
    def paginas_visuales(self) -> list[int]:
        """Páginas cuyo contenido no se entiende solo con el texto (escaneadas o con gráficos)."""
        return sorted(set(self.escaneadas) | set(self.con_graficos))

    @property
    def caracteres(self) -> int:
        return sum(p.caracteres for p in self.info_paginas)

    @property
    def tokens_texto(self) -> int:
        """Tokens aproximados del texto, contando las páginas escaneadas como si ya tuvieran OCR."""
        sin_texto = len(self.escaneadas)
        return int(self.caracteres / self.caracteres_por_token) + sin_texto * self.tokens_por_pagina_sin_texto

    @property
    def palabras(self) -> int:
        return sum(p.palabras for p in self.info_paginas) + len(self.escaneadas) * self.palabras_por_pagina_sin_texto

    def resumen(self) -> str:
        partes = [
            f"{self.paginas} páginas",
            f"{self.tamano_mb:.1f} MB".replace(".", ","),
            f"~{self.palabras:,} palabras".replace(",", "."),
            f"~{self.tokens_texto:,} tokens".replace(",", "."),
        ]
        if self.escaneadas:
            partes.append(f"{len(self.escaneadas)} escaneadas")
        if self.con_graficos:
            partes.append(f"{len(self.con_graficos)} con gráficos o imágenes")
        return " · ".join(partes)


def _cobertura_imagenes(page: pymupdf.Page) -> float:
    area_pagina = abs(page.rect) or 1
    total = 0.0
    for info in page.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & page.rect
        if not r.is_empty:
            total += abs(r)
    return min(1.0, total / area_pagina)


def _texto_y_ocr_previo(page: pymupdf.Page) -> tuple[str, bool]:
    texto = page.get_text("text")
    if len(texto.strip()) < MIN_CARACTERES_TEXTO:
        return texto, False
    visibles = invisibles = 0
    for bloque in page.get_text("dict", flags=0)["blocks"]:
        for linea in bloque.get("lines", []):
            for span in linea["spans"]:
                n = len(span["text"].strip())
                if span.get("char_flags", _TEXTO_VISIBLE) & _TEXTO_VISIBLE:
                    visibles += n
                else:
                    invisibles += n
    return texto, invisibles > visibles


def _contar_dibujos(page: pymupdf.Page) -> int:
    try:
        return len(page.get_cdrawings())
    except Exception:
        return 0


def clasificar(info: InfoPagina) -> str:
    if info.caracteres < MIN_CARACTERES_TEXTO:
        if info.cobertura_imagen >= COBERTURA_ESCANEO:
            return "escaneada"
        if info.cobertura_imagen > 0.02 or info.dibujos >= MIN_DIBUJOS_GRAFICA:
            return "visual"
        return "vacia"
    return "texto"


def diagnosticar(
    ruta: str | Path,
    progreso: Callable[[int, int], None] | None = None,
    parametros_tokens: dict | None = None,
) -> Diagnostico:
    """Analiza el PDF sin extraer nada. Tarda unos segundos incluso con cientos de páginas."""
    ruta = Path(ruta)
    doc = pymupdf.open(ruta)
    try:
        if doc.needs_pass:
            raise ValueError("El PDF está protegido con contraseña. Ábrelo y guárdalo sin contraseña primero.")
        meta = doc.metadata or {}
        diag = Diagnostico(
            ruta=ruta,
            tamano_bytes=ruta.stat().st_size,
            paginas=doc.page_count,
            cifrado=bool(meta.get("encryption")),
            titulo=(meta.get("title") or "").strip(),
            autor=(meta.get("author") or "").strip(),
            toc=doc.get_toc(simple=True),
        )
        if parametros_tokens:
            diag.caracteres_por_token = parametros_tokens.get("caracteres_por_token", diag.caracteres_por_token)
            diag.tokens_por_pagina_sin_texto = parametros_tokens.get(
                "tokens_por_pagina_sin_texto", diag.tokens_por_pagina_sin_texto
            )
            diag.palabras_por_pagina_sin_texto = parametros_tokens.get(
                "palabras_por_pagina_sin_texto", diag.palabras_por_pagina_sin_texto
            )
        for page in doc:
            texto, ocr_previo = _texto_y_ocr_previo(page)
            limpio = texto.strip()
            info = InfoPagina(
                numero=page.number + 1,
                etiqueta=page.get_label() or "",
                caracteres=len(limpio),
                palabras=len(limpio.split()),
                cobertura_imagen=_cobertura_imagenes(page),
                dibujos=_contar_dibujos(page),
                ocr_previo=ocr_previo,
            )
            info.tipo = clasificar(info)
            diag.info_paginas.append(info)
            if progreso:
                progreso(page.number + 1, doc.page_count)
        return diag
    finally:
        doc.close()
