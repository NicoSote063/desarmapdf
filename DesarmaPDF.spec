# Receta de PyInstaller para crear DesarmaPDF.exe (carpeta con el programa y sus librerías).
# Uso:  pyinstaller DesarmaPDF.spec --noconfirm
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

# Datos del programa (versión y marca) leídos de desarmapdf/__init__.py
_init = Path("desarmapdf/__init__.py").read_text(encoding="utf-8")
VERSION = re.search(r'__version__ = "([^"]+)"', _init).group(1)
MARCA = re.search(r'MARCA = "([^"]+)"', _init).group(1)
_numeros = tuple(int(x) for x in re.findall(r"\d+", VERSION)[:3]) + (0,)

# Propiedades del .exe (clic derecho → Propiedades → Detalles): lo «firma» como de Sotelo Industries
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=_numeros, prodvers=_numeros),
    kids=[
        StringFileInfo([
            StringTable("240A04B0", [  # español (Colombia), Unicode
                StringStruct("CompanyName", MARCA),
                StringStruct("FileDescription", "DesarmaPDF: prepara PDFs largos para IAs"),
                StringStruct("FileVersion", VERSION),
                StringStruct("InternalName", "DesarmaPDF"),
                StringStruct("LegalCopyright", f"© 2026 {MARCA} · AGPL-3.0"),
                StringStruct("OriginalFilename", "DesarmaPDF.exe"),
                StringStruct("ProductName", "DesarmaPDF"),
                StringStruct("ProductVersion", VERSION),
            ])
        ]),
        VarFileInfo([VarStruct("Translation", [0x240A, 1200])]),
    ],
)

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
    version=version_info,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="DesarmaPDF", upx=False)
