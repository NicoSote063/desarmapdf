import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

import crear_pdfs_prueba  # noqa: E402


@pytest.fixture(scope="session")
def pdfs(tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("pdfs")
    return {
        # 4 capítulos x 7 páginas = 28 páginas: incluye tabla (p. 11), imagen (p. 17) y gráfica (p. 28)
        "informe": crear_pdfs_prueba.crear_informe_largo(carpeta, capitulos=4, paginas_por_capitulo=7),
        "corto": crear_pdfs_prueba.crear_corto(carpeta),
        "escaneado": crear_pdfs_prueba.crear_escaneado(carpeta),
    }
