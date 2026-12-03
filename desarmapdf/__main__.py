"""Punto de entrada.

- `python -m desarmapdf` abre la ventana.
- `python -m desarmapdf ARCHIVO.pdf [opciones]` usa la línea de comandos.
- `DesarmaPDF.exe` abre la ventana (si recibe un PDF, por ejemplo al soltarlo sobre el ícono, lo carga).
- `DesarmaPDF.exe --cli ARCHIVO.pdf [opciones]` usa la línea de comandos desde el .exe.
"""

import multiprocessing
import sys


def _consola_del_exe() -> None:
    """El .exe no tiene consola propia.

    Si la salida ya va a algún lado (`> archivo.txt`, una tubería), se usa tal cual. Si no, se conecta a la
    consola de quien lo llamó para poder imprimir en pantalla.
    """
    for flujo in (sys.stdout, sys.stderr):
        if flujo is not None:
            try:
                flujo.reconfigure(errors="replace")
            except Exception:
                pass
    if sys.platform != "win32" or sys.stdout is not None:
        return
    try:
        import ctypes

        if ctypes.windll.kernel32.AttachConsole(-1):
            consola = open("CONOUT$", "w", encoding="utf-8", errors="replace")  # noqa: SIM115
            sys.stdout = consola
            if sys.stderr is None:
                sys.stderr = consola
    except Exception:
        pass


def main() -> int:
    multiprocessing.freeze_support()
    congelado = getattr(sys, "frozen", False)
    if congelado and len(sys.argv) > 1 and sys.argv[1] == "--cli":
        _consola_del_exe()
        del sys.argv[1]
        from .cli import main as cli_main

        return cli_main()
    if len(sys.argv) > 1 and not congelado:
        from .cli import main as cli_main

        return cli_main()
    # El logo de Sotelo Industries se ve mientras se importan las librerías pesadas de la ventana
    from . import NOMBRE
    from .pantalla_de_carga import PantallaDeCarga
    from .rutas import recurso

    carga = PantallaDeCarga(NOMBRE, recurso("datos/marca"))
    from .gui import main as gui_main

    return gui_main(carga)


if __name__ == "__main__":
    sys.exit(main())
