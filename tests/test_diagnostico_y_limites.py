from pathlib import Path

from desarmapdf.diagnostico import Diagnostico, InfoPagina, diagnosticar
from desarmapdf.limites import DIVIDIR, NO_SUBE, OK, PARCIAL, cargar_limites, evaluar


def test_diagnostico_informe(pdfs):
    d = diagnosticar(pdfs["informe"])
    assert d.paginas == 28
    assert not d.escaneadas
    assert d.toc and d.toc[0][0] == 1
    assert d.tokens_texto > 5000


def test_diagnostico_escaneado(pdfs):
    d = diagnosticar(pdfs["escaneado"])
    assert d.escaneadas == [1, 2, 3]


def _diag_falso(paginas: int, mb: float = 5, escaneadas: int = 0, graficos: int = 0, chars_por_pagina: int = 3000):
    info = []
    for n in range(1, paginas + 1):
        if n <= escaneadas:
            info.append(InfoPagina(n, "", 0, 0, 1.0, 0, False, "escaneada"))
        elif n <= escaneadas + graficos:
            info.append(InfoPagina(n, "", chars_por_pagina, chars_por_pagina // 6, 0.3, 0, False, "texto"))
        else:
            info.append(InfoPagina(n, "", chars_por_pagina, chars_por_pagina // 6, 0.0, 0, False, "texto"))
    return Diagnostico(Path("x.pdf"), int(mb * 1024 * 1024), paginas, False, "", "", [], info)


def _estado(veredictos, ia):
    return next(v for v in veredictos if v.ia == ia).estado


def test_pdf_corto_cabe_en_todas():
    v = evaluar(_diag_falso(20), cargar_limites())
    assert {x.estado for x in v} == {OK}


def test_claude_pierde_imagenes_sobre_100_paginas():
    v = evaluar(_diag_falso(150, graficos=5, chars_por_pagina=1500), cargar_limites())
    assert _estado(v, "claude") == PARCIAL


def test_claude_no_sube_sobre_1000_paginas():
    v = evaluar(_diag_falso(1200, chars_por_pagina=500), cargar_limites())
    assert _estado(v, "claude") == NO_SUBE


def test_documento_enorme_se_divide():
    v = evaluar(_diag_falso(900, chars_por_pagina=4000), cargar_limites())
    assert _estado(v, "claude") == DIVIDIR
    assert _estado(v, "notebooklm") == DIVIDIR  # 900 x ~666 palabras = ~600.000 > 500.000


def test_notebooklm_divide_por_palabras():
    v = evaluar(_diag_falso(900, chars_por_pagina=6000), cargar_limites())
    assert _estado(v, "notebooklm") == DIVIDIR


def test_gemini_no_sube_sobre_100_mb():
    v = evaluar(_diag_falso(50, mb=150), cargar_limites())
    assert _estado(v, "gemini") == NO_SUBE


def test_partes_cabe_en_una_sola():
    from desarmapdf.limites import describir_partes

    texto = describir_partes(_diag_falso(100, chars_por_pagina=1000), 80000)  # ~27.800 tokens
    assert "cabe en una sola parte" in texto


def test_partes_usa_la_densidad_del_pdf():
    from desarmapdf.limites import describir_partes

    d = _diag_falso(500, chars_por_pagina=3000)  # ~833 tokens por página, ~416.700 en total
    texto = describir_partes(d, 80000)
    assert "unas 6 partes" in texto
    assert "≈96 páginas" in texto  # 80.000 / 833 (antes decía ≈53 con el promedio fijo de 1.500)


def test_comparar_tokens_cuenta_las_imagenes_de_claude():
    from desarmapdf.limites import comparar_tokens

    corto = comparar_tokens(_diag_falso(59, chars_por_pagina=1650), cargar_limites())
    assert "veces más" in corto  # texto ~27.000 + 59 páginas x 1.568 tokens de imagen
    largo = comparar_tokens(_diag_falso(150, chars_por_pagina=1650), cargar_limites())
    assert "solo lee el texto" in largo


def test_pasos_con_partes_cuando_el_texto_no_cabe(tmp_path):
    from desarmapdf.instrucciones import instrucciones

    limites = cargar_limites()
    d = _diag_falso(500, chars_por_pagina=3000)  # ~416.700 tokens: no cabe en una conversación de Claude
    v = next(x for x in evaluar(d, limites) if x.ia == "claude")
    partes = [f"partes/parte_{i:02d}_de_06_p.md" for i in range(1, 7)]
    ins = instrucciones("claude", d, v, partes, [], "md", tmp_path, limites)
    texto = " ".join(ins.pasos)
    assert "solo la parte que corresponde" in texto and "parte_01_de_06" in texto and "son 6" in texto
    assert not ins.atajo
