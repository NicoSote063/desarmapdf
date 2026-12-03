"""Pantalla de carga de Sotelo Industries para programas de escritorio con tkinter o CustomTkinter.

Muestra el logo de la marca y "Cargando <programa>…" desde que el programa arranca hasta que su ventana está
lista. Solo usa la librería estándar (tkinter y el PNG nativo de Tk), así que se puede mostrar antes de importar
las librerías pesadas, que es justo cuando el programa tarda.

Copia este archivo y los tres `sotelo-carga-*.png` dentro del proyecto. Uso:

    from pantalla_de_carga import PantallaDeCarga

    carga = PantallaDeCarga("MiPrograma", carpeta_de_los_png)   # se ve de inmediato
    import librerias_pesadas                                     # mientras tanto, el logo
    ventana = MiVentana()
    carga.entregar(ventana)    # al cumplirse el tiempo mínimo cierra el logo y muestra la ventana
    ventana.mainloop()

Si algo falla al mostrarla, no hace nada: una pantalla de carga nunca debe impedir que el programa abra.
"""

from __future__ import annotations

import sys
import time
import tkinter
from pathlib import Path

FONDO = "#07080C"  # Obsidiana, el mismo fondo de los PNG
BORDE = "#1B2547"
TEXTO = "#9AA3BD"
ACENTO = "#2F55E0"  # Voltio
MINIMO = 1.5  # segundos que se ve el logo aunque el programa cargue más rápido


class PantallaDeCarga:
    def __init__(self, programa: str, carpeta: Path | str, minimo: float = MINIMO):
        self.inicio = time.monotonic()
        self.minimo = minimo
        self.raiz: tkinter.Tk | None = None
        try:
            self._mostrar(programa, Path(carpeta))
        except Exception:
            self.cerrar()

    def _mostrar(self, programa: str, carpeta: Path) -> None:
        if sys.platform == "win32":
            try:  # nítida en pantallas con escala de 125 % o más (CustomTkinter hace lo mismo al importarse)
                import ctypes

                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                pass
        raiz = tkinter.Tk()
        self.raiz = raiz
        if getattr(tkinter, "_default_root", None) is raiz:
            tkinter._default_root = None  # la raíz por defecto debe ser la ventana del programa, no esta
        raiz.withdraw()
        raiz.overrideredirect(True)
        raiz.attributes("-topmost", True)
        raiz.configure(bg=FONDO, highlightthickness=1, highlightbackground=BORDE, highlightcolor=BORDE)

        escala = raiz.winfo_fpixels("1i") / 96
        pct = 200 if escala >= 1.75 else 150 if escala >= 1.25 else 100

        def px(n: float) -> int:
            return round(n * escala)

        archivo = carpeta / f"sotelo-carga-{pct}.png"
        self.imagen = tkinter.PhotoImage(master=raiz, file=str(archivo))  # Tk borra la imagen sin esta referencia
        tkinter.Label(raiz, image=self.imagen, bg=FONDO, bd=0).pack(padx=px(80), pady=(px(44), px(14)))
        tkinter.Label(raiz, text=f"Cargando {programa}…", bg=FONDO, fg=TEXTO, font=("Segoe UI", 10)).pack(
            pady=(0, px(30))
        )
        tkinter.Frame(raiz, bg=ACENTO, height=px(3)).pack(fill="x", side="bottom")

        raiz.update_idletasks()
        ancho, alto = raiz.winfo_reqwidth(), raiz.winfo_reqheight()
        x = (raiz.winfo_screenwidth() - ancho) // 2
        y = (raiz.winfo_screenheight() - alto) // 2 - alto // 6
        raiz.geometry(f"{ancho}x{alto}+{x}+{y}")
        raiz.deiconify()
        raiz.update()

    def entregar(self, ventana) -> None:
        """Oculta `ventana` y la muestra en lugar del logo cuando se cumple el tiempo mínimo."""
        if self.raiz is None:
            return
        ventana.withdraw()
        espera = max(0.0, self.minimo - (time.monotonic() - self.inicio))
        ventana.after(round(espera * 1000), lambda: self._cambiar(ventana))

    def _cambiar(self, ventana) -> None:
        self.cerrar()
        ventana.deiconify()
        ventana.lift()
        ventana.focus_force()

    def cerrar(self) -> None:
        if self.raiz is not None:
            try:
                self.raiz.destroy()
            except tkinter.TclError:
                pass
            self.raiz = None
