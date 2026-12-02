"""Archivo de arranque para el .exe (PyInstaller necesita un script, no un paquete)."""

import sys

from desarmapdf.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
