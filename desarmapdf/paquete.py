"""Arma la carpeta "desarmada" del PDF: textos, partes, imágenes, tablas, guía e índice para la IA."""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

import pymupdf

from . import MARCA, NOMBRE, __version__
from .diagnostico import Diagnostico, diagnosticar
from .extraccion import OpcionesExtraccion, PaginaExtraida, extraer
from .limites import Veredicto, _fmt, cargar_limites, comparar_tokens, evaluar, tokens_por_parte
from .instrucciones import COMPLETO, LEEME, instrucciones
from .partes import Parte, crear_partes, dividir, inicios_de_capitulo

GUIA = "GUIA_DE_USO.md"


@dataclass
class Opciones:
    carpeta_salida: Path | None = None  # None: junto al PDF
    ia_principal: str = "claude"
    tokens_por_parte: int | None = None  # None: según la IA principal
    extension: str = "md"  # "md" o "txt"
    partir_pdf: str = "auto"  # auto | si | no
    extraccion: OpcionesExtraccion = field(default_factory=OpcionesExtraccion)


@dataclass
class Resultado:
    carpeta: Path
    diagnostico: Diagnostico
    veredictos: list[Veredicto]
    partes: list[Parte]
    pdf_partes: list[str]
    archivos: list[str]


def _marcador(p: PaginaExtraida) -> str:
    if p.etiqueta and p.etiqueta != str(p.numero):
        return f"[[Página {p.numero} · numeración impresa «{p.etiqueta}»]]"
    return f"[[Página {p.numero}]]"


def _texto_pagina(p: PaginaExtraida, prefijo: str) -> str:
    bloques = [_marcador(p)]
    if p.imagen_pagina:
        nota = f"> **Página como imagen:** `paginas/{p.imagen_pagina}` ({p.motivo_imagen}"
        if p.ocr:
            nota += "; texto obtenido con OCR, verifica las cifras"
        bloques.append(nota + ").")
    if p.aviso:
        bloques.append(f"> **Aviso:** {p.aviso}")
    if p.texto:
        texto = p.texto
        if prefijo:
            texto = texto.replace("](imagenes/", f"]({prefijo}imagenes/")
        bloques.append(texto)
    return "\n\n".join(bloques)


def _tokens(texto: str, caracteres_por_token: float) -> int:
    return int(len(texto) / caracteres_por_token)


def _carpeta_destino(pdf: Path, opciones: Opciones) -> Path:
    base = opciones.carpeta_salida or pdf.parent
    nombre = re.sub(r"[^\w\- .]", "_", pdf.stem).strip(" _.") or "documento"
    carpeta = base / f"{nombre}_para_IA"
    n = 2
    while carpeta.exists():
        carpeta = base / f"{nombre}_para_IA_{n}"
        n += 1
    return carpeta


def _guardar_tablas(carpeta: Path, paginas: list[PaginaExtraida]) -> list[str]:
    tablas = [t for p in paginas for t in p.tablas]
    if not tablas:
        return []
    dir_tablas = carpeta / "tablas"
    dir_tablas.mkdir(exist_ok=True)
    archivos = []
    for t in tablas:
        ruta = dir_tablas / f"{t.archivo}.csv"
        with ruta.open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(t.filas)
        archivos.append(f"tablas/{ruta.name}")
    try:
        from openpyxl import Workbook

        libro = Workbook()
        libro.remove(libro.active)
        for t in tablas:
            hoja = libro.create_sheet(t.archivo[:31])
            if t.titulo:
                hoja.append([t.titulo])
            for fila in t.filas:
                hoja.append(fila)
        libro.save(dir_tablas / "tablas.xlsx")
        archivos.append("tablas/tablas.xlsx")
    except ImportError:
        pass
    return archivos


def _partir_pdf(diag: Diagnostico, carpeta: Path, max_paginas: int) -> list[str]:
    """Parte el PDF original en bloques de hasta max_paginas (respetando capítulos si se puede)."""
    bloques = dividir([1.0] * diag.paginas, max_paginas, inicios_de_capitulo(diag.toc, niveles=1))
    destino = carpeta / "pdf_partes"
    destino.mkdir(exist_ok=True)
    archivos = []
    origen = pymupdf.open(diag.ruta)
    try:
        nombre = re.sub(r"[^\w\- .]", "_", diag.ruta.stem).strip() or "documento"
        for a, b, _ in bloques:
            nuevo = pymupdf.open()
            nuevo.insert_pdf(origen, from_page=a - 1, to_page=b - 1)
            datos = nuevo.tobytes(garbage=3, deflate=True)
            nuevo.close()
            ruta = destino / f"{nombre}_p{a:03d}-{b:03d}.pdf"
            ruta.write_bytes(datos)
            archivos.append(f"pdf_partes/{ruta.name}")
    finally:
        origen.close()
    return archivos


def _leeme(diag, paginas, partes, ext, pdf_partes, archivos_tablas, fecha) -> str:
    n_ocr = sum(1 for p in paginas if p.ocr)
    figuras = [f for p in paginas for f in p.figuras]
    visuales = [p for p in paginas if p.imagen_pagina]
    tablas = [t for p in paginas for t in p.tablas]
    tokens_total = sum(pt.peso for pt in partes)
    pagina_a_parte = {n: pt.indice for pt in partes for n in range(pt.inicio, pt.fin + 1)}

    L = [
        f"# Instrucciones para la IA: «{diag.nombre}»",
        "",
        f"Este paquete contiene el documento **{diag.nombre}** ({diag.paginas} páginas) convertido a texto "
        f"por {NOMBRE} {__version__} ({MARCA}) el {fecha}. Léelo antes de responder.",
        "",
        "## Cómo está organizado",
        "",
        f"- `{COMPLETO}.{ext}`: todo el texto del documento.",
    ]
    if len(partes) > 1:
        L.append(f"- `partes/`: el mismo texto dividido en {len(partes)} partes (puede que solo tengas algunas).")
    L += [
        "- Cada página empieza con un marcador `[[Página N]]`: N es el número de página del PDF original "
        "(como en el visor de PDF), no necesariamente el número impreso.",
        "- Se quitaron los encabezados y pies de página repetidos.",
        "- Las tablas están en formato Markdown dentro del texto.",
    ]
    if figuras:
        L.append(
            "- Las figuras aparecen como `![Imagen pNNN_KK.png — pie de figura](imagenes/...)`. No puedes verlas "
            "desde el texto: si una respuesta depende de una figura, pide al usuario que te suba ese archivo."
        )
    if visuales:
        L.append(
            "- Algunas páginas se guardaron completas como imagen (`paginas/pNNN.jpg`): escaneadas o con contenido "
            "gráfico. Si necesitas verlas, pide el archivo."
        )
    if n_ocr:
        L.append(
            f"- {n_ocr} páginas eran escaneadas y su texto se obtuvo con OCR: las cifras pueden tener errores."
        )
    L += [
        "",
        "## Reglas al responder",
        "",
        "1. Cita la página de cada dato con el formato (p. N), usando los marcadores `[[Página N]]`.",
        "2. Si algo no aparece en el texto que tienes, dilo claramente; no lo completes con suposiciones.",
        "3. Si la respuesta depende de una figura, de una página escaneada o de una cifra leída con OCR, adviértelo.",
    ]
    if len(partes) > 1:
        L.append("4. Si solo tienes algunas partes, indica qué partes (y páginas) necesitarías para responder completo.")
    L += [
        "",
        "## Ficha del documento",
        "",
        "| Dato | Valor |",
        "|---|---|",
        f"| Archivo | {diag.nombre} |",
    ]
    if diag.titulo:
        L.append(f"| Título | {diag.titulo} |")
    if diag.autor:
        L.append(f"| Autor | {diag.autor} |")
    L += [
        f"| Páginas | {diag.paginas} |",
        f"| Tokens del texto (aprox.) | {int(tokens_total):,} |".replace(",", "."),
        f"| Figuras extraídas | {len(figuras)} |",
        f"| Tablas | {len(tablas)} |",
        f"| Páginas con OCR | {n_ocr} |",
    ]
    if diag.toc:
        L += ["", "## Índice", ""]
        for nivel, titulo, pagina in diag.toc:
            if nivel > 3:
                continue
            parte = f" · parte {pagina_a_parte[pagina]}" if len(partes) > 1 and pagina in pagina_a_parte else ""
            L.append(f"{'  ' * (nivel - 1)}- {titulo} — p. {pagina}{parte}")
    if len(partes) > 1:
        L += ["", "## Partes", "", "| Parte | Archivo | Páginas | Tokens aprox. | Capítulos que empiezan aquí |", "|---|---|---|---|---|"]
        for pt in partes:
            caps = "; ".join(pt.secciones) or "—"
            L.append(
                f"| {pt.indice} | `partes/{_nombre_parte(pt, len(partes), ext)}` | {pt.inicio}–{pt.fin} | "
                f"{int(pt.peso):,} | {caps} |".replace(",", ".")
            )
    if figuras or visuales:
        L += ["", "## Figuras y páginas guardadas como imagen", "", "| Archivo | Página | Descripción |", "|---|---|---|"]
        for f in figuras:
            L.append(f"| `imagenes/{f.archivo}` | {f.pagina} | {f.pie or '—'} |")
        for p in visuales:
            L.append(f"| `paginas/{p.imagen_pagina}` | {p.numero} | {p.motivo_imagen} |")
    if tablas:
        L += ["", "## Tablas", "", "| Archivo | Página | Filas × columnas | Título |", "|---|---|---|---|"]
        for t in tablas:
            L.append(f"| `tablas/{t.archivo}.csv` | {t.pagina} | {len(t.filas)} × {len(t.filas[0])} | {t.titulo or '—'} |")
    if pdf_partes:
        L += ["", "## PDF original partido", ""]
        L += [f"- `{a}`" for a in pdf_partes]
    return "\n".join(L) + "\n"


def _nombre_parte(pt: Parte, total: int, ext: str) -> str:
    return f"parte_{pt.indice:02d}_de_{total:02d}_{pt.rango}.{ext}"


def _linea_partes(diag, partes, maximo) -> str:
    total = sum(p.peso for p in partes)
    if len(partes) <= 1:
        return f"El texto (~{_fmt(total)} tokens) cabe en una sola parte (tope: {_fmt(maximo)} tokens), así que no se dividió."
    return (
        f"El texto (~{_fmt(total)} tokens) se dividió en {len(partes)} partes de hasta {_fmt(maximo)} tokens "
        f"(≈{_fmt(diag.paginas / len(partes))} páginas cada una). Dividir no agrega tokens: es el mismo texto en trozos."
    )


def _guia(carpeta, diag, veredictos, partes, pdf_partes, ext, limites, fecha, maximo) -> str:
    L = [
        f"# Guía de uso: {diag.nombre}",
        "",
        f"Preparado con {NOMBRE} {__version__}, de {MARCA}, el {fecha}. {diag.resumen()}.",
        f"Límites de las IAs revisados el {limites.get('actualizado', '?')}.",
        "",
        "## Tokens",
        "",
        f"- {comparar_tokens(diag, limites)}",
        f"- {_linea_partes(diag, partes, maximo)}",
        "",
        "## ¿Qué subir a cada IA?",
        "",
    ]
    nombres_partes = [f"partes/{_nombre_parte(pt, len(partes), ext)}" for pt in partes] if len(partes) > 1 else []
    tokens = sum(pt.peso for pt in partes)
    simbolos = {"ok": "✅", "parcial": "⚠️", "dividir": "✂️", "no": "❌"}
    for v in veredictos:
        L.append(f"### {simbolos.get(v.estado, '')} {v.nombre}: {v.etiqueta}")
        L.append("")
        L += [f"- {m}" for m in v.motivos]
        L.append("")
        ins = instrucciones(v.ia, diag, v, nombres_partes, pdf_partes, ext, carpeta, limites, tokens)
        L.append("**Paso a paso:**")
        L.append("")
        if ins.atajo:
            L += [f"> {ins.atajo}", ""]
        L += [f"{i}. {paso}" for i, paso in enumerate(ins.pasos, 1)]
        L.append("")
    L += [
        "## Archivos de esta carpeta",
        "",
        f"- `{LEEME}.{ext}`: instrucciones e índice para la IA. **Súbelo siempre junto con el texto.**",
        f"- `{COMPLETO}.{ext}`: todo el texto, con marcadores `[[Página N]]`.",
    ]
    if len(partes) > 1:
        L.append(f"- `partes/`: el texto en {len(partes)} partes de hasta ~{int(max(p.peso for p in partes)):,} tokens.".replace(",", "."))
    if (carpeta / "imagenes").exists():
        L.append("- `imagenes/`: figuras y gráficas recortadas.")
    if (carpeta / "paginas").exists():
        L.append("- `paginas/`: páginas completas como imagen (escaneadas o con gráficos), para verlas o verificarlas.")
    if (carpeta / "tablas").exists():
        L.append("- `tablas/`: cada tabla en CSV y todas juntas en `tablas.xlsx`.")
    if pdf_partes:
        L.append("- `pdf_partes/`: el PDF original en trozos de hasta 100 páginas (Claude sí ve sus imágenes).")
    L += [
        "- `manifiesto.json`: los mismos datos en formato para programas.",
        "",
        "## Cómo preguntar",
        "",
        "Primer mensaje sugerido:",
        "",
        "> Te adjunto el documento «" + diag.nombre + "» preparado con DesarmaPDF. Lee primero "
        f"{LEEME}.{ext} y respeta sus reglas (cita la página de cada dato). Mi pregunta es: …",
        "",
        "- Haz preguntas concretas en vez de «analiza esto».",
        "- Si el documento es largo, pregunta por capítulos o rangos de páginas.",
        "- Verifica siempre las cifras importantes contra el PDF original (o contra `paginas/`).",
        "- Para trabajar con tablas, abre `tablas/tablas.xlsx`.",
    ]
    return "\n".join(L) + "\n"


def desarmar(
    ruta_pdf: str | Path,
    opciones: Opciones | None = None,
    progreso: Callable[[int, int, str], None] | None = None,
    cancelar: Callable[[], bool] | None = None,
    diag: Diagnostico | None = None,
) -> Resultado:
    opciones = opciones or Opciones()
    ruta_pdf = Path(ruta_pdf)
    limites = cargar_limites()
    if diag is None:
        diag = diagnosticar(ruta_pdf, parametros_tokens=limites.get("tokens"))
    veredictos = evaluar(diag, limites)
    ext = "txt" if opciones.extension == "txt" else "md"
    fecha = dt.date.today().isoformat()

    carpeta = _carpeta_destino(ruta_pdf, opciones)
    carpeta.mkdir(parents=True)

    paginas = extraer(diag, carpeta, opciones.extraccion, progreso, cancelar)

    if progreso:
        progreso(diag.paginas, diag.paginas, "Escribiendo archivos…")
    textos = [_texto_pagina(p, "") for p in paginas]
    pesos = [_tokens(t, diag.caracteres_por_token) for t in textos]
    maximo = opciones.tokens_por_parte or tokens_por_parte(opciones.ia_principal, limites)
    partes = crear_partes(pesos, maximo, diag.toc)

    archivos = []
    encabezado = f"# {diag.titulo or diag.ruta.stem}\n\n> Texto completo de «{diag.nombre}» ({diag.paginas} páginas). Instrucciones en {LEEME}.{ext}.\n\n"
    (carpeta / f"{COMPLETO}.{ext}").write_text(encabezado + "\n\n".join(textos) + "\n", encoding="utf-8")
    archivos.append(f"{COMPLETO}.{ext}")

    if len(partes) > 1:
        dir_partes = carpeta / "partes"
        dir_partes.mkdir()
        for pt in partes:
            cuerpo = "\n\n".join(_texto_pagina(p, "../") for p in paginas[pt.inicio - 1:pt.fin])
            caps = f" Capítulos que empiezan aquí: {'; '.join(pt.secciones)}." if pt.secciones else ""
            cabecera = (
                f"# {diag.titulo or diag.ruta.stem} — parte {pt.indice} de {len(partes)} (páginas {pt.inicio}–{pt.fin})\n\n"
                f"> Fragmento de «{diag.nombre}» ({diag.paginas} páginas).{caps} "
                f"El índice completo y las instrucciones están en {LEEME}.{ext}.\n\n"
            )
            nombre = _nombre_parte(pt, len(partes), ext)
            (dir_partes / nombre).write_text(cabecera + cuerpo + "\n", encoding="utf-8")
            archivos.append(f"partes/{nombre}")

    archivos_tablas = _guardar_tablas(carpeta, paginas) if opciones.extraccion.exportar_tablas else []
    archivos += archivos_tablas

    pdf_partes: list[str] = []
    claude = limites["ias"].get("claude", {})
    max_pag = int(claude.get("pdf_paginas_con_imagenes", 100))
    if opciones.partir_pdf == "si" or (
        opciones.partir_pdf == "auto" and diag.paginas > max_pag and diag.paginas_visuales
    ):
        if progreso:
            progreso(diag.paginas, diag.paginas, "Partiendo el PDF original…")
        pdf_partes = _partir_pdf(diag, carpeta, max_pag)
        archivos += pdf_partes

    (carpeta / f"{LEEME}.{ext}").write_text(
        _leeme(diag, paginas, partes, ext, pdf_partes, archivos_tablas, fecha), encoding="utf-8"
    )
    (carpeta / GUIA).write_text(
        _guia(carpeta, diag, veredictos, partes, pdf_partes, ext, limites, fecha, maximo), encoding="utf-8"
    )
    archivos = [f"{LEEME}.{ext}", GUIA] + archivos

    manifiesto = {
        "programa": f"{NOMBRE} {__version__}",
        "marca": MARCA,
        "fecha": fecha,
        "origen": {
            "archivo": diag.nombre,
            "tamano_bytes": diag.tamano_bytes,
            "paginas": diag.paginas,
            "titulo": diag.titulo,
            "autor": diag.autor,
        },
        "limites_actualizados": limites.get("actualizado"),
        "veredictos": [asdict(v) for v in veredictos],
        "partes": [asdict(pt) | {"archivo": f"partes/{_nombre_parte(pt, len(partes), ext)}"} for pt in partes]
        if len(partes) > 1
        else [],
        "pdf_partes": pdf_partes,
        "paginas": [
            {
                "numero": p.numero,
                "etiqueta": p.etiqueta,
                "tipo": diag.info_paginas[p.numero - 1].tipo,
                "ocr": p.ocr,
                "tokens": pesos[p.numero - 1],
                "imagen_pagina": f"paginas/{p.imagen_pagina}" if p.imagen_pagina else None,
                "figuras": [asdict(f) for f in p.figuras],
                "tablas": [{"archivo": f"tablas/{t.archivo}.csv", "titulo": t.titulo, "filas": len(t.filas)} for t in p.tablas],
                "aviso": p.aviso or None,
            }
            for p in paginas
        ],
    }
    (carpeta / "manifiesto.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
    archivos.append("manifiesto.json")

    return Resultado(carpeta, diag, veredictos, partes, pdf_partes, archivos)
