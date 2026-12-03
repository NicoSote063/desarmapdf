"""Qué hacer con la carpeta desarmada en cada IA: pasos concretos con los nombres reales de los archivos.

Lo usan la ventana (panel «Qué hacer ahora»), la guía de uso y la línea de comandos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .diagnostico import Diagnostico
from .limites import OK, Veredicto, _fmt, tokens_pdf_original

LEEME = "00_LEEME_PARA_LA_IA"
COMPLETO = "01_documento_completo"

# Página para empezar en cada IA (limites_ias.json puede cambiarla con "url")
URLS = {
    "claude": "https://claude.ai/new",
    "chatgpt": "https://chatgpt.com/",
    "gemini": "https://gemini.google.com/app",
    "notebooklm": "https://notebooklm.google.com/",
}


@dataclass
class Instrucciones:
    ia: str
    nombre: str
    url: str
    estado: str
    atajo: str = ""  # cuando el PDF original ya sirve tal cual
    pasos: list[str] = field(default_factory=list)
    mensaje: str = ""  # primer mensaje sugerido, para copiar y pegar


def instrucciones(
    ia: str,
    diag: Diagnostico,
    veredicto: Veredicto,
    partes: list[str],
    pdf_partes: list[str],
    ext: str,
    carpeta: Path,
    limites: dict,
    tokens_paquete: int | None = None,
) -> Instrucciones:
    """Pasos para usar el paquete en `ia`.

    `partes` son las rutas de los archivos de partes/ (vacía si el texto no se dividió) y `pdf_partes` las de
    pdf_partes/. `tokens_paquete` es lo que pesa el texto ya extraído (si no se da, se usa la estimación).
    """
    lim = limites["ias"].get(ia, {})
    leeme, completo = f"{LEEME}.{ext}", f"{COMPLETO}.{ext}"
    tokens = tokens_paquete if tokens_paquete is not None else diag.tokens_texto
    visuales = (carpeta / "imagenes").exists() or (carpeta / "paginas").exists()
    tablas = (carpeta / "tablas" / "tablas.xlsx").exists()
    nombre = lim.get("nombre", veredicto.nombre)
    ins = Instrucciones(ia, nombre, lim.get("url", URLS.get(ia, "")), veredicto.estado)

    def lista_partes() -> str:
        if len(partes) <= 2:
            return " y ".join(partes)
        return f"{partes[0]} … {partes[-1].split('/')[-1]}"

    mensaje_paquete = (
        f"Te adjunto el documento «{diag.nombre}» preparado con DesarmaPDF. Lee primero {leeme} y sigue sus "
        "reglas: cita la página de cada dato ([[Página N]]) y avísame si algo no está en el texto. Mi pregunta es: "
    )

    if ia == "notebooklm":
        cabe = diag.palabras <= lim.get("fuente_max_palabras", 500000)
        if veredicto.estado == OK:
            ins.atajo = f"Este PDF cabe como una sola fuente: también puedes agregar «{diag.nombre}» tal cual."
        ins.pasos.append("Abre NotebookLM y crea un cuaderno nuevo.")
        if len(partes) > 1:
            ins.pasos.append(
                f"Agrega como fuentes los {len(partes)} archivos de la carpeta partes/ (puedes seleccionarlos todos a la vez)."
            )
        elif cabe:
            ins.pasos.append(f"Agrega {completo} como fuente.")
        else:
            ins.pasos.append(
                f"El texto (~{_fmt(diag.palabras)} palabras) pasa del límite de una fuente y este paquete no está "
                "dividido: desármalo otra vez con «IA principal: NotebookLM» y agrega cada parte como fuente."
            )
        ins.pasos.append(f"El {leeme} es opcional aquí: NotebookLM ya muestra de qué fuente sale cada respuesta.")
        if visuales:
            ins.pasos.append("Las gráficas y páginas escaneadas están en imagenes/ y paginas/, para verificarlas tú.")
        ins.pasos.append("Escribe tu pregunta en el chat del cuaderno (puedes pegar el primer mensaje sugerido).")
        ins.mensaje = (
            "Responde solo con lo que dicen las fuentes y cita la página de cada dato (los marcadores [[Página N]]). "
            "Mi pregunta es: "
        )
        return ins

    contexto = lim.get("contexto_tokens", 200000)
    margen = 0.9 if ia == "gemini" else 0.6  # deja espacio para conversar
    cabe = tokens <= contexto * margen

    if veredicto.estado == OK:
        if ia == "claude":
            original = tokens_pdf_original(diag, ia, lim)
            ins.atajo = (
                f"Este PDF ya cabe en Claude: puedes subir «{diag.nombre}» tal cual (ve también las gráficas, pero gasta "
                f"~{_fmt(original)} tokens). Con el paquete gasta ~{_fmt(tokens)} y te cita cada página."
            )
        elif ia == "gemini":
            ins.atajo = (
                f"Este PDF ya cabe en Gemini y ve todas sus páginas: puedes subir «{diag.nombre}» tal cual. "
                "El paquete sirve para que cite páginas y para trabajar las tablas."
            )
        else:
            ins.atajo = (
                f"Este PDF ya cabe en {nombre}: puedes subir «{diag.nombre}» tal cual. "
                "El paquete sirve para que cite páginas y para trabajar las tablas."
            )

    proyecto = {"claude": "un Proyecto", "chatgpt": "un Proyecto", "gemini": "un Gem"}.get(ia, "un proyecto")
    ins.pasos.append(f"Abre {nombre} y empieza una conversación nueva (o {proyecto}, si vas a volver a este documento).")

    if cabe:
        ins.pasos.append(f"Adjunta {leeme} y {completo}.")
    elif len(partes) > 1:
        ins.pasos.append(
            f"Adjunta {leeme} y solo la parte que corresponde a tu pregunta ({lista_partes()}; son {len(partes)}). "
            f"El {leeme} dice qué páginas tiene cada parte."
        )
        if ia == "chatgpt":
            ins.pasos.append(
                f"Para preguntas puntuales también sirve {completo} entero; para resúmenes o análisis completos, "
                "una parte por conversación."
            )
        else:
            ins.pasos.append(
                f"Para un resumen de todo: una conversación por parte, o sube todas las partes a {proyecto}."
            )
    else:
        ins.pasos.append(
            f"Adjunta {leeme} y {completo}. Ojo: el texto (~{_fmt(tokens)} tokens) es largo para una conversación "
            f"de {nombre}; pregunta por capítulos, o desarma otra vez con «IA principal: {nombre}» para dividirlo."
        )

    if visuales:
        extra = ""
        if pdf_partes:
            extra = f", o el bloque de pdf_partes/ que la contiene ({nombre} sí ve las imágenes de esos PDF cortos)"
        ins.pasos.append(
            f"Si tu pregunta depende de una gráfica o página escaneada, adjunta también su imagen de imagenes/ o paginas/{extra}."
        )
    if tablas:
        ins.pasos.append("Para trabajar con cifras, adjunta además tablas/tablas.xlsx.")
    ins.pasos.append("Pega el primer mensaje sugerido (botón «Copiar primer mensaje») y escribe tu pregunta al final.")
    ins.mensaje = mensaje_paquete
    return ins


def instrucciones_de_resultado(res, ia: str, limites: dict) -> Instrucciones:
    """Lo mismo, a partir del resultado de paquete.desarmar()."""
    ext = next((a.rsplit(".", 1)[-1] for a in res.archivos if a.startswith(LEEME + ".")), "md")
    partes = [a for a in res.archivos if a.startswith("partes/")]
    veredicto = next((v for v in res.veredictos if v.ia == ia), None) or res.veredictos[0]
    tokens = sum(p.peso for p in res.partes) if res.partes else None
    return instrucciones(ia, res.diagnostico, veredicto, partes, res.pdf_partes, ext, res.carpeta, limites, tokens)


def como_texto(ins: Instrucciones) -> str:
    """Versión para la consola."""
    lineas = [f"Qué hacer ahora en {ins.nombre} ({ins.url}):"]
    if ins.atajo:
        lineas.append(f"  {ins.atajo}")
    lineas += [f"  {i}. {p}" for i, p in enumerate(ins.pasos, 1)]
    if ins.mensaje:
        lineas.append(f"  Primer mensaje sugerido: «{ins.mensaje}…»")
    return "\n".join(lineas)
