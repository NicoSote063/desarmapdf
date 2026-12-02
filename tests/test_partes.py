from desarmapdf.partes import crear_partes, dividir


def test_respeta_el_maximo():
    bloques = dividir([10.0] * 20, 35)
    assert all(peso <= 35 for _, _, peso in bloques)
    assert bloques[0] == (1, 3, 30.0)
    assert bloques[-1][1] == 20


def test_cubre_todas_las_paginas_sin_huecos():
    bloques = dividir([7.0, 3.0, 12.0, 9.0, 1.0, 30.0, 2.0, 2.0], 20)
    paginas = [p for a, b, _ in bloques for p in range(a, b + 1)]
    assert paginas == list(range(1, 9))


def test_prefiere_cortar_en_capitulos():
    # capítulos en las páginas 1, 5 y 9; bloques de hasta 6 páginas
    bloques = dividir([1.0] * 12, 6, {1, 5, 9})
    assert [(a, b) for a, b, _ in bloques] == [(1, 4), (5, 8), (9, 12)]


def test_pagina_mas_grande_que_el_maximo():
    bloques = dividir([5.0, 50.0, 5.0], 10)
    assert [(a, b) for a, b, _ in bloques] == [(1, 1), (2, 2), (3, 3)]


def test_partes_con_secciones():
    toc = [[1, "Uno", 1], [1, "Dos", 4], [2, "Dos.1", 5]]
    partes = crear_partes([10.0] * 6, 30, toc)
    assert [p.secciones for p in partes] == [["Uno"], ["Dos"]]
