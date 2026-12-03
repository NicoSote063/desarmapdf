import csv
import json

import pytest

from desarmapdf import ocr
from desarmapdf.extraccion import OpcionesExtraccion
from desarmapdf.paquete import COMPLETO, GUIA, LEEME, Opciones, desarmar


@pytest.fixture(scope="module")
def informe(pdfs, tmp_path_factory):
    salida = tmp_path_factory.mktemp("salida")
    opciones = Opciones(carpeta_salida=salida, tokens_por_parte=4000, partir_pdf="si",
                        extraccion=OpcionesExtraccion(ocr=False))
    return desarmar(pdfs["informe"], opciones)


def test_archivos_principales(informe):
    c = informe.carpeta
    for nombre in (f"{LEEME}.md", f"{COMPLETO}.md", GUIA, "manifiesto.json"):
        assert (c / nombre).is_file(), nombre


def test_quita_encabezados_y_pies(informe):
    texto = (informe.carpeta / f"{COMPLETO}.md").read_text(encoding="utf-8")
    assert "Documento de prueba" not in texto
    assert "Página 3 de 28" not in texto
    assert "[[Página 1]]" in texto and "[[Página 28]]" in texto


def test_titulos_con_niveles(informe):
    texto = (informe.carpeta / f"{COMPLETO}.md").read_text(encoding="utf-8")
    assert "\n# **Capítulo 2." in texto
    assert "\n## **2.1 Resultados regionales**" in texto


def test_partes_respetan_tamano_y_cubren_todo(informe):
    assert len(informe.partes) > 1
    paginas = [n for p in informe.partes for n in range(p.inicio, p.fin + 1)]
    assert paginas == list(range(1, 29))
    archivos = sorted((informe.carpeta / "partes").glob("parte_*.md"))
    assert len(archivos) == len(informe.partes)
    assert "../imagenes/" in "".join(a.read_text(encoding="utf-8") for a in archivos)


def test_tabla_exportada(informe):
    csvs = list((informe.carpeta / "tablas").glob("*.csv"))
    assert csvs
    with csvs[0].open(encoding="utf-8-sig") as f:
        filas = list(csv.reader(f))
    assert filas[0][0] == "Región"
    assert ["Total", "56.950", "2,7", "9.086.340"] in filas
    assert (informe.carpeta / "tablas" / "tablas.xlsx").is_file()


def test_figuras_extraidas(informe):
    imagenes = sorted(p.name for p in (informe.carpeta / "imagenes").glob("*.png"))
    assert "p017_01.png" in imagenes  # imagen raster
    assert "p028_01.png" in imagenes  # gráfica vectorial
    texto = (informe.carpeta / f"{COMPLETO}.md").read_text(encoding="utf-8")
    assert "](imagenes/p017_01.png)" in texto


def test_pdf_partido(informe):
    trozos = list((informe.carpeta / "pdf_partes").glob("*.pdf"))
    assert len(trozos) == 1  # 28 páginas caben en un bloque de 100


def test_manifiesto(informe):
    datos = json.loads((informe.carpeta / "manifiesto.json").read_text(encoding="utf-8"))
    assert datos["origen"]["paginas"] == 28
    assert len(datos["paginas"]) == 28
    assert {v["ia"] for v in datos["veredictos"]} == {"claude", "chatgpt", "gemini", "notebooklm"}


def test_formato_txt(pdfs, tmp_path):
    res = desarmar(pdfs["corto"], Opciones(carpeta_salida=tmp_path, extension="txt"))
    assert (res.carpeta / f"{COMPLETO}.txt").is_file()
    assert (res.carpeta / f"{LEEME}.txt").is_file()


def test_carpeta_no_se_sobrescribe(pdfs, tmp_path):
    a = desarmar(pdfs["corto"], Opciones(carpeta_salida=tmp_path))
    b = desarmar(pdfs["corto"], Opciones(carpeta_salida=tmp_path))
    assert a.carpeta != b.carpeta


def test_escaneado_sin_ocr_guarda_imagenes(pdfs, tmp_path):
    res = desarmar(pdfs["escaneado"], Opciones(carpeta_salida=tmp_path, extraccion=OpcionesExtraccion(ocr=False)))
    assert len(list((res.carpeta / "paginas").glob("*.jpg"))) == 3


@pytest.mark.skipif(not ocr.hay_datos("rapido"), reason="faltan los datos de OCR (se descargan al primer uso)")
def test_escaneado_con_ocr(pdfs, tmp_path):
    res = desarmar(pdfs["escaneado"], Opciones(carpeta_salida=tmp_path))
    texto = (res.carpeta / f"{COMPLETO}.md").read_text(encoding="utf-8")
    assert "Acta de reunión número 2" in texto
    assert "OCR" in texto


def test_pasos_para_claude_nombran_los_archivos(informe):
    from desarmapdf.instrucciones import instrucciones_de_resultado
    from desarmapdf.limites import cargar_limites

    ins = instrucciones_de_resultado(informe, "claude", cargar_limites())
    texto = " ".join(ins.pasos)
    assert f"{LEEME}.md" in texto and f"{COMPLETO}.md" in texto  # el texto cabe entero en Claude
    assert "tablas/tablas.xlsx" in texto
    assert ins.atajo  # el PDF de prueba también sube tal cual
    assert ins.url.startswith("https://claude.ai")
    assert LEEME in ins.mensaje


def test_pasos_para_notebooklm_usan_las_partes(informe):
    from desarmapdf.instrucciones import instrucciones_de_resultado
    from desarmapdf.limites import cargar_limites

    ins = instrucciones_de_resultado(informe, "notebooklm", cargar_limites())
    assert f"los {len(informe.partes)} archivos de la carpeta partes/" in " ".join(ins.pasos)


def test_guia_tiene_paso_a_paso(informe):
    guia = (informe.carpeta / GUIA).read_text(encoding="utf-8")
    assert "**Paso a paso:**" in guia
    assert "1. Abre Claude" in guia
