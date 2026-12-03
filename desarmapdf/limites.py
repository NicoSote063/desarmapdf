"""Límites de cada IA y veredicto de si un PDF se puede subir tal cual.

Los límites viven en datos/limites_ias.json. Al abrir, el programa intenta descargar la versión
más reciente desde GitHub, así se pueden actualizar sin publicar una versión nueva del programa.
"""

from __future__ import annotations

import json
import math
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from . import REPO_GITHUB
from .diagnostico import Diagnostico
from .rutas import carpeta_usuario, recurso

URL_LIMITES = f"https://raw.githubusercontent.com/{REPO_GITHUB}/main/desarmapdf/datos/limites_ias.json"
ARCHIVO_CACHE = "limites_ias.json"

# Estados del veredicto, de mejor a peor
OK = "ok"  # se puede subir el PDF original sin perder nada
PARCIAL = "parcial"  # sube, pero la IA no verá todo (imágenes, escaneos) o no lo leerá completo
DIVIDIR = "dividir"  # no cabe de una vez: hay que usar las partes
NO_SUBE = "no"  # el archivo supera el límite de subida

ETIQUETAS = {
    OK: "Listo para subir",
    PARCIAL: "Sube, pero con pérdidas",
    DIVIDIR: "Usar las partes",
    NO_SUBE: "No se puede subir",
}


@dataclass
class Veredicto:
    ia: str
    nombre: str
    estado: str
    motivos: list[str] = field(default_factory=list)
    que_subir: list[str] = field(default_factory=list)
    notas: list[str] = field(default_factory=list)

    @property
    def etiqueta(self) -> str:
        return ETIQUETAS[self.estado]


def _fecha(datos: dict) -> str:
    return str(datos.get("actualizado", "0000-00-00"))


def _valido(datos: dict) -> bool:
    return isinstance(datos, dict) and datos.get("version_esquema") == 1 and isinstance(datos.get("ias"), dict)


def cargar_limites() -> dict:
    """Usa la copia descargada si es más nueva que la que viene con el programa."""
    incluidos = json.loads(recurso("datos/limites_ias.json").read_text(encoding="utf-8"))
    cache = carpeta_usuario() / ARCHIVO_CACHE
    if cache.exists():
        try:
            descargados = json.loads(cache.read_text(encoding="utf-8"))
            if _valido(descargados) and _fecha(descargados) > _fecha(incluidos):
                return descargados
        except (OSError, ValueError):
            pass
    return incluidos


def actualizar_limites(timeout: float = 5.0) -> dict | None:
    """Descarga los límites desde GitHub. Devuelve los datos nuevos o None si no hubo cambios/conexión."""
    try:
        peticion = urllib.request.Request(URL_LIMITES, headers={"User-Agent": "DesarmaPDF"})
        with urllib.request.urlopen(peticion, timeout=timeout) as resp:
            datos = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    if not _valido(datos):
        return None
    actuales = cargar_limites()
    if _fecha(datos) <= _fecha(actuales):
        return None
    (carpeta_usuario() / ARCHIVO_CACHE).write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return datos


def _fmt(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")


def _pags(n: int, singular: str = "", plural: str = "") -> str:
    """'1 página escaneada' / '3 páginas escaneadas'."""
    texto = f"{n} página" if n == 1 else f"{n} páginas"
    adjetivo = singular if n == 1 else plural
    return f"{texto} {adjetivo}".strip()


def tokens_pdf_original(d: Diagnostico, ia: str, lim: dict) -> int:
    """Tokens aproximados que gasta la IA al recibir el PDF original (texto + imagen de cada página si la mira)."""
    if ia == "claude":
        if d.paginas <= lim.get("pdf_paginas_con_imagenes", 100):
            return d.tokens_texto + d.paginas * lim.get("tokens_imagen_por_pagina", 1568)
        return d.tokens_texto  # con más páginas solo lee el texto
    if ia == "gemini":
        return d.tokens_texto + d.paginas * lim.get("tokens_imagen_por_pagina", 258)
    return d.tokens_texto


def comparar_tokens(d: Diagnostico, limites: dict | None = None) -> str:
    """Una línea que compara lo que cuesta el texto del paquete con el PDF original en Claude."""
    limites = limites or cargar_limites()
    texto = f"Texto del paquete (.md): ~{_fmt(d.tokens_texto)} tokens"
    claude = limites["ias"].get("claude")
    if not claude or d.paginas > claude.get("pdf_max_paginas", 1000):
        return texto + "."
    original = tokens_pdf_original(d, "claude", claude)
    if original > d.tokens_texto:
        veces = f"{original / max(1, d.tokens_texto):.1f}".replace(".", ",")
        detalle = f"lee el texto y además mira cada página como imagen: ~{veces} veces más"
    else:
        detalle = "con más de 100 páginas solo lee el texto"
    return f"{texto} · PDF original en Claude: ~{_fmt(original)} tokens ({detalle})."


def describir_partes(d: Diagnostico, tope: int) -> str:
    """Explica el tope de las partes con la densidad real de este PDF (no un promedio genérico)."""
    densidad = d.tokens_texto / max(1, d.paginas)  # tokens por página de este documento
    if d.tokens_texto <= tope:
        return (
            f"Este PDF (~{_fmt(d.tokens_texto)} tokens) cabe en una sola parte: no se divide "
            f"(tope por parte: {_fmt(tope)} tokens)."
        )
    n = math.ceil(d.tokens_texto / tope)
    paginas = tope / densidad if densidad else d.paginas
    return (
        f"Se dividirá en unas {n} partes de hasta {_fmt(tope)} tokens "
        f"(≈{_fmt(paginas)} páginas de este PDF cada una). Dividir no agrega tokens: es el mismo texto en trozos."
    )


def _evaluar_claude(d: Diagnostico, lim: dict) -> Veredicto:
    v = Veredicto("claude", lim["nombre"], OK, notas=list(lim.get("notas", [])))
    max_img = lim["pdf_paginas_con_imagenes"]
    tokens = tokens_pdf_original(d, "claude", lim)
    if d.tamano_mb > lim["pdf_max_mb"]:
        v.estado = NO_SUBE
        v.motivos.append(f"Pesa {d.tamano_mb:.0f} MB y el máximo es {lim['pdf_max_mb']} MB.")
    if d.paginas > lim["pdf_max_paginas"]:
        v.estado = NO_SUBE
        v.motivos.append(f"Tiene {d.paginas} páginas y el máximo es {lim['pdf_max_paginas']}.")
    if v.estado == OK and tokens > lim["contexto_tokens"] * 0.9:
        v.estado = DIVIDIR
        v.motivos.append(
            f"Ocupa unos {_fmt(tokens)} tokens y en una conversación caben unos {_fmt(lim['contexto_tokens'])}."
        )
    if v.estado == OK and d.paginas > max_img:
        if d.escaneadas:
            v.estado = PARCIAL
            v.motivos.append(
                f"Tiene más de {max_img} páginas, así que Claude solo lee el texto: "
                f"no verá {_pags(len(d.escaneadas), 'escaneada', 'escaneadas')}."
            )
        elif d.con_graficos:
            v.estado = PARCIAL
            v.motivos.append(
                f"Tiene más de {max_img} páginas, así que Claude solo lee el texto: "
                f"no verá las gráficas o imágenes de {_pags(len(d.con_graficos))}."
            )
    if v.estado == OK:
        v.motivos.append(
            f"Cabe completo (~{_fmt(tokens)} de ~{_fmt(lim['contexto_tokens'])} tokens, contando la imagen de cada "
            "página) y Claude puede ver también las imágenes."
        )
        v.que_subir.append("El PDF original, directamente.")
    else:
        v.que_subir.append("00_LEEME_PARA_LA_IA.md primero.")
        if d.tokens_texto <= lim["contexto_tokens"] * 0.6:
            v.que_subir.append("01_documento_completo.md (todo el texto cabe).")
        else:
            v.que_subir.append("Las partes de la carpeta partes/, una o pocas por conversación, según la pregunta.")
        if d.paginas_visuales:
            v.que_subir.append(
                "Si la pregunta depende de una gráfica o página escaneada: la imagen correspondiente de imagenes/ o paginas/, "
                f"o el trozo de pdf_partes/ (bloques de hasta {max_img} páginas, donde Claude sí ve las imágenes)."
            )
        v.que_subir.append(
            f"Para usarlo seguido, crea un Proyecto y sube ahí los .md (máx. {lim.get('proyecto_max_mb', 30)} MB por archivo)."
        )
    return v


def _evaluar_chatgpt(d: Diagnostico, lim: dict) -> Veredicto:
    v = Veredicto("chatgpt", lim["nombre"], OK, notas=list(lim.get("notas", [])))
    if d.tamano_mb > lim["pdf_max_mb"]:
        v.estado = NO_SUBE
        v.motivos.append(f"Pesa {d.tamano_mb:.0f} MB y el máximo es {lim['pdf_max_mb']} MB.")
    elif d.tokens_texto > lim["tokens_max_archivo"]:
        v.estado = DIVIDIR
        v.motivos.append(
            f"Tiene unos {_fmt(d.tokens_texto)} tokens; ChatGPT ignora lo que pase de {_fmt(lim['tokens_max_archivo'])}."
        )
    else:
        if d.escaneadas:
            v.estado = PARCIAL
            v.motivos.append(f"Tiene {_pags(len(d.escaneadas), 'escaneada', 'escaneadas')} que ChatGPT podría no leer.")
        if d.tokens_texto > lim["contexto_tokens"] * 0.9:
            v.estado = PARCIAL
            v.motivos.append(
                "Es más largo de lo que ChatGPT lee de una vez: buscará fragmentos en vez de leerlo entero "
                "(bien para preguntas puntuales, mal para resúmenes completos)."
            )
    if v.estado == OK:
        v.motivos.append("Cabe y ChatGPT puede leerlo completo.")
        v.que_subir.append("El PDF original, directamente.")
    else:
        v.que_subir.append("00_LEEME_PARA_LA_IA.md primero.")
        if d.tokens_texto <= lim["contexto_tokens"] * 0.6:
            v.que_subir.append("01_documento_completo.md.")
        else:
            v.que_subir.append(
                "Para preguntas puntuales: 01_documento_completo.md. Para resúmenes o análisis completos: las partes, una por una."
            )
    return v


def _evaluar_gemini(d: Diagnostico, lim: dict) -> Veredicto:
    v = Veredicto("gemini", lim["nombre"], OK, notas=list(lim.get("notas", [])))
    tokens = tokens_pdf_original(d, "gemini", lim)
    if d.tamano_mb > lim["pdf_max_mb"]:
        v.estado = NO_SUBE
        v.motivos.append(f"Pesa {d.tamano_mb:.0f} MB y el máximo es {lim['pdf_max_mb']} MB.")
    if d.paginas > lim["pdf_max_paginas"]:
        v.estado = NO_SUBE
        v.motivos.append(f"Tiene {d.paginas} páginas y el máximo es {lim['pdf_max_paginas']}.")
    if v.estado == OK and tokens > lim["contexto_tokens"] * 0.9:
        v.estado = DIVIDIR
        v.motivos.append(f"Ocupa unos {_fmt(tokens)} tokens y caben unos {_fmt(lim['contexto_tokens'])}.")
    if v.estado == OK:
        v.motivos.append(
            f"Cabe completo (~{_fmt(tokens)} de ~{_fmt(lim['contexto_tokens'])} tokens) y Gemini ve también "
            "las imágenes de todas las páginas."
        )
        v.que_subir.append("El PDF original, directamente.")
    else:
        v.que_subir.append("00_LEEME_PARA_LA_IA.md y 01_documento_completo.md, o las partes si no cabe.")
        if d.paginas_visuales:
            v.que_subir.append("Los trozos de pdf_partes/ si necesitas que vea las gráficas o escaneos.")
    return v


def _evaluar_notebooklm(d: Diagnostico, lim: dict) -> Veredicto:
    v = Veredicto("notebooklm", lim["nombre"], OK, notas=list(lim.get("notas", [])))
    if d.tamano_mb > lim["fuente_max_mb"]:
        v.estado = DIVIDIR
        v.motivos.append(f"Pesa {d.tamano_mb:.0f} MB y cada fuente admite {lim['fuente_max_mb']} MB.")
    if d.palabras > lim["fuente_max_palabras"]:
        v.estado = DIVIDIR
        v.motivos.append(
            f"Tiene unas {_fmt(d.palabras)} palabras y cada fuente admite {_fmt(lim['fuente_max_palabras'])}."
        )
    if v.estado == OK and d.escaneadas:
        v.estado = PARCIAL
        v.motivos.append(f"Tiene {_pags(len(d.escaneadas), 'escaneada', 'escaneadas')}; el texto con OCR del paquete es más fiable.")
    if v.estado == OK:
        v.motivos.append("Cabe como una sola fuente.")
        v.que_subir.append("El PDF original como fuente.")
    else:
        v.que_subir.append("Cada archivo de partes/ como una fuente distinta (o 01_documento_completo.md si cabe).")
    return v


_EVALUADORES = {
    "claude": _evaluar_claude,
    "chatgpt": _evaluar_chatgpt,
    "gemini": _evaluar_gemini,
    "notebooklm": _evaluar_notebooklm,
}


def evaluar(d: Diagnostico, limites: dict | None = None) -> list[Veredicto]:
    limites = limites or cargar_limites()
    veredictos = []
    for clave, datos in limites["ias"].items():
        evaluador = _EVALUADORES.get(clave)
        if evaluador is None:
            continue
        try:
            veredictos.append(evaluador(d, datos))
        except KeyError:
            continue  # un JSON nuevo con campos que esta versión no conoce
    return veredictos


def tokens_por_parte(ia: str, limites: dict | None = None) -> int:
    limites = limites or cargar_limites()
    return int(limites["ias"].get(ia, {}).get("tokens_por_parte", 80000))


def nombres_ias(limites: dict | None = None) -> dict[str, str]:
    limites = limites or cargar_limites()
    return {clave: datos.get("nombre", clave) for clave, datos in limites["ias"].items()}


def ruta_cache() -> Path:
    return carpeta_usuario() / ARCHIVO_CACHE
