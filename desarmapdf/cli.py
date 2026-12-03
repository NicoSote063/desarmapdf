"""Uso por línea de comandos:  python -m desarmapdf ARCHIVO.pdf [opciones]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import FIRMA, NOMBRE, __version__, ocr
from .instrucciones import como_texto, instrucciones_de_resultado
from .diagnostico import diagnosticar
from .extraccion import OpcionesExtraccion
from .limites import (
    actualizar_limites,
    cargar_limites,
    comparar_tokens,
    describir_partes,
    evaluar,
    nombres_ias,
    tokens_por_parte,
)
from .paquete import Opciones, desarmar

SIMBOLOS = {"ok": "[OK]", "parcial": "[!]", "dividir": "[PARTES]", "no": "[NO]"}


def _argumentos(argv):
    ias = list(nombres_ias().keys())
    p = argparse.ArgumentParser(
        prog="desarmapdf",
        description=f"{NOMBRE} {__version__}: prepara un PDF largo para analizarlo con IAs. {FIRMA}.",
    )
    p.add_argument("pdf", type=Path, help="archivo PDF")
    p.add_argument("--diagnostico", action="store_true", help="solo revisar si se puede subir, sin generar archivos")
    p.add_argument("--salida", type=Path, help="carpeta donde crear el paquete (por defecto, junto al PDF)")
    p.add_argument("--ia", choices=ias, default="claude", help="IA principal: define el tamaño de las partes")
    p.add_argument("--tokens-por-parte", type=int, help="tamaño máximo de cada parte, en tokens")
    p.add_argument("--txt", action="store_true", help="guardar los textos como .txt en vez de .md")
    p.add_argument("--sin-ocr", action="store_true", help="no leer las páginas escaneadas")
    p.add_argument("--ocr-preciso", action="store_true", help="OCR más lento pero más exacto con cifras")
    p.add_argument("--sin-imagenes", action="store_true", help="no extraer figuras")
    p.add_argument("--sin-paginas", action="store_true", help="no guardar páginas visuales como imagen")
    p.add_argument("--sin-tablas", action="store_true", help="no exportar tablas a CSV/Excel")
    p.add_argument("--partir-pdf", choices=["auto", "si", "no"], default="auto",
                   help="partir el PDF original en bloques de 100 páginas (auto: si es largo y tiene gráficos)")
    return p.parse_args(argv)


def _imprimir_veredictos(diag, veredictos, limites):
    print(f"\n{diag.nombre}: {diag.resumen()}")
    print(comparar_tokens(diag, limites) + "\n")
    for v in veredictos:
        print(f"{SIMBOLOS[v.estado]:9} {v.nombre}: {v.etiqueta}")
        for m in v.motivos:
            print(f"          - {m}")
    print()


def main(argv=None) -> int:
    args = _argumentos(argv if argv is not None else sys.argv[1:])
    if not args.pdf.is_file():
        print(f"No encuentro el archivo: {args.pdf}", file=sys.stderr)
        return 2
    actualizar_limites(timeout=3)
    limites = cargar_limites()

    print("Revisando el PDF…")
    diag = diagnosticar(args.pdf, parametros_tokens=limites.get("tokens"))
    _imprimir_veredictos(diag, evaluar(diag, limites), limites)
    print(describir_partes(diag, args.tokens_por_parte or tokens_por_parte(args.ia, limites)) + "\n")
    if args.diagnostico:
        return 0

    calidad = "preciso" if args.ocr_preciso else "rapido"
    usar_ocr = not args.sin_ocr and bool(diag.escaneadas)
    if usar_ocr and not ocr.hay_datos(calidad):
        try:
            ocr.descargar_idiomas(calidad, progreso=print)
        except Exception as e:  # noqa: BLE001
            print(f"No se pudieron descargar los datos de OCR ({e}). Sigo sin OCR.")
            usar_ocr = False

    opciones = Opciones(
        carpeta_salida=args.salida,
        ia_principal=args.ia,
        tokens_por_parte=args.tokens_por_parte,
        extension="txt" if args.txt else "md",
        partir_pdf=args.partir_pdf,
        extraccion=OpcionesExtraccion(
            ocr=usar_ocr,
            calidad_ocr=calidad,
            extraer_imagenes=not args.sin_imagenes,
            paginas_como_imagen=not args.sin_paginas,
            exportar_tablas=not args.sin_tablas,
        ),
    )

    def progreso(hechas, total, mensaje):
        print(f"  [{hechas:>4}/{total}] {mensaje}", flush=True)

    res = desarmar(args.pdf, opciones, progreso=progreso, diag=diag)
    print(f"\nListo: {res.carpeta}")
    print(f"  {len(res.partes)} parte(s), {len(res.archivos)} archivos. La guía completa está en GUIA_DE_USO.md.\n")
    print(como_texto(instrucciones_de_resultado(res, args.ia, limites)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
