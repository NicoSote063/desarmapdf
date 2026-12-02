# Receta de PyInstaller para crear DesarmaPDF.exe (carpeta con el programa y sus librerías).
# Uso:  pyinstaller DesarmaPDF.spec --noconfirm
from PyInstaller.utils.hooks import collect_all

datas = [("desarmapdf/datos", "desarmapdf/datos")]
binaries = []
hiddenimports = []
for paquete in ("pymupdf", "pymupdf4llm", "customtkinter", "tkinterdnd2"):
    d, b, h = collect_all(paquete)
    datas += d
    binaries += b
    hiddenimports += h
a = Analysis(
    ["lanzador.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "PIL", "matplotlib", "pandas", "IPython", "llama_index", "pymupdf4llm.llama"],
    noarchive=False,
)


def _sin_devel(entradas):
    # Archivos de desarrollo de MuPDF (cabeceras y .lib): no se necesitan para ejecutar
    return [e for e in entradas if "mupdf-devel" not in (str(e[0]) + str(e[1])).replace("\\", "/")]


a.datas = _sin_devel(a.datas)
a.binaries = _sin_devel(a.binaries)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DesarmaPDF",
    icon="desarmapdf/datos/icono.ico",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="DesarmaPDF", upx=False)
