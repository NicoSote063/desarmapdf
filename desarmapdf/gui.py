"""Ventana del programa: arrastrar un PDF, ver si cabe en cada IA y desarmarlo."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter
import traceback
import warnings
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from . import NOMBRE, __version__, ocr
from .actualizaciones import buscar_version_nueva
from .diagnostico import diagnosticar
from .extraccion import Cancelado, OpcionesExtraccion
from .instrucciones import instrucciones_de_resultado
from .limites import (
    actualizar_limites,
    cargar_limites,
    comparar_tokens,
    describir_partes,
    evaluar,
    nombres_ias,
    tokens_por_parte,
)
from .paquete import GUIA, Opciones, desarmar
from .rutas import carpeta_usuario, recurso

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    _BASE_DND = TkinterDnD.DnDWrapper
except Exception:  # sin arrastrar y soltar, la ventana sigue funcionando con el botón
    TkinterDnD = None
    DND_FILES = None
    _BASE_DND = object

# Estados con los colores de Sotelo Industries (versión de fondo claro: texto blanco legible en ambos modos)
COLORES = {
    "ok": ("#0F7A55", "#0F7A55"),
    "parcial": ("#8A5A00", "#8A5A00"),
    "dividir": ("#2F55E0", "#2F55E0"),
    "no": ("#C42B2B", "#C42B2B"),
}
GRIS = ("#5f6368", "#a0a4a8")
REGISTRO = "registro_errores.txt"


def _abrir(ruta: Path) -> None:
    if sys.platform == "win32":
        os.startfile(ruta)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(ruta)])
    else:
        subprocess.Popen(["xdg-open", str(ruta)])


def _fmt(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")


class App(ctk.CTk, _BASE_DND):
    def __init__(self):
        super().__init__()
        if TkinterDnD is not None:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
            except Exception:
                pass
        self.title(f"{NOMBRE} {__version__}")
        self.geometry("880x860")
        self.minsize(720, 560)
        self.cola: queue.Queue = queue.Queue()
        self.limites = cargar_limites()
        self.ias = nombres_ias(self.limites)
        self.ruta: Path | None = None
        self.diag = None
        self.carpeta_salida: Path | None = None
        self.resultado = None
        self.trabajando = False
        self.evento_cancelar = threading.Event()

        self._construir()
        if TkinterDnD is not None and hasattr(self, "TkdndVersion"):
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._al_soltar)
        self._poner_icono()
        self.after(100, self._revisar_cola)
        threading.Thread(target=self._tareas_de_inicio, daemon=True).start()

    # ------------------------------------------------------------------ interfaz
    def _construir(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        cuerpo = ctk.CTkScrollableFrame(self, fg_color="transparent")
        cuerpo.grid(row=0, column=0, sticky="nsew", padx=8, pady=(8, 0))
        cuerpo.grid_columnconfigure(0, weight=1)
        self.cuerpo = cuerpo

        cab = ctk.CTkFrame(cuerpo, fg_color="transparent")
        cab.grid(row=0, column=0, sticky="ew", padx=12, pady=(6, 4))
        ctk.CTkLabel(cab, text=NOMBRE, font=ctk.CTkFont(size=26, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(
            cab,
            text="Revisa si un PDF se puede subir a Claude, ChatGPT, Gemini o NotebookLM y, si no, lo desarma "
            "en textos, partes, imágenes y tablas listos para la IA.",
            text_color=GRIS, wraplength=780, justify="left",
        ).pack(anchor="w")

        # Zona para soltar el PDF
        self.zona = ctk.CTkFrame(cuerpo, height=110, border_width=2, corner_radius=12)
        self.zona.grid(row=1, column=0, sticky="ew", padx=12, pady=10)
        self.zona.grid_columnconfigure(0, weight=1)
        texto_zona = "Arrastra un PDF aquí o haz clic para elegirlo" if hasattr(self, "TkdndVersion") else "Haz clic para elegir un PDF"
        self.lbl_zona = ctk.CTkLabel(self.zona, text=texto_zona, font=ctk.CTkFont(size=16), height=90, cursor="hand2")
        self.lbl_zona.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        for w in (self.zona, self.lbl_zona):
            w.bind("<Button-1>", lambda _e: self._elegir_pdf())

        # Diagnóstico
        self.marco_diag = ctk.CTkFrame(cuerpo, corner_radius=12)
        self.marco_diag.grid_columnconfigure(1, weight=1)
        self.lbl_archivo = ctk.CTkLabel(self.marco_diag, text="", font=ctk.CTkFont(size=16, weight="bold"), anchor="w")
        self.lbl_archivo.grid(row=0, column=0, columnspan=2, sticky="ew", padx=14, pady=(12, 0))
        self.lbl_resumen = ctk.CTkLabel(self.marco_diag, text="", text_color=GRIS, anchor="w", justify="left", wraplength=780)
        self.lbl_resumen.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 4))
        self.lbl_tokens = ctk.CTkLabel(self.marco_diag, text="", anchor="w", justify="left", wraplength=780)
        self.lbl_tokens.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 8))
        self.filas_veredicto = []

        # Opciones
        self.marco_opc = ctk.CTkFrame(cuerpo, corner_radius=12)
        self.marco_opc.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self.marco_opc, text="Opciones", font=ctk.CTkFont(size=15, weight="bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(10, 4)
        )
        ctk.CTkLabel(self.marco_opc, text="IA principal").grid(row=1, column=0, sticky="w", padx=14, pady=4)
        nombres = list(self.ias.values())
        self.var_ia = ctk.StringVar(value=nombres[0] if nombres else "")
        ctk.CTkOptionMenu(self.marco_opc, values=nombres, variable=self.var_ia, command=lambda _v: self._actualizar_tamano_parte()).grid(
            row=1, column=1, sticky="w", padx=6, pady=4
        )
        self.lbl_parte = ctk.CTkLabel(self.marco_opc, text="", text_color=GRIS, anchor="w", justify="left", wraplength=440)
        self.lbl_parte.grid(row=1, column=2, sticky="ew", padx=(6, 14))

        ctk.CTkLabel(self.marco_opc, text="Formato del texto").grid(row=2, column=0, sticky="w", padx=14, pady=4)
        self.var_formato = ctk.StringVar(value=".md (recomendado)")
        ctk.CTkSegmentedButton(self.marco_opc, values=[".md (recomendado)", ".txt"], variable=self.var_formato).grid(
            row=2, column=1, columnspan=2, sticky="w", padx=6, pady=4
        )

        self.var_ocr = ctk.BooleanVar(value=True)
        self.var_ocr_preciso = ctk.BooleanVar(value=False)
        self.var_imagenes = ctk.BooleanVar(value=True)
        self.var_paginas = ctk.BooleanVar(value=True)
        self.var_tablas = ctk.BooleanVar(value=True)
        self.var_partir = ctk.BooleanVar(value=False)
        casillas = [
            (self.var_ocr, "Leer páginas escaneadas (OCR)"),
            (self.var_ocr_preciso, "OCR preciso (más lento, mejor con cifras)"),
            (self.var_partir, "Partir el PDF en bloques de 100 páginas"),
            (self.var_imagenes, "Guardar figuras y gráficas"),
            (self.var_paginas, "Guardar páginas visuales como imagen"),
            (self.var_tablas, "Exportar tablas a CSV y Excel"),
        ]
        marco_casillas = ctk.CTkFrame(self.marco_opc, fg_color="transparent")
        marco_casillas.grid(row=3, column=0, columnspan=3, sticky="ew", padx=8, pady=(4, 0))
        marco_casillas.grid_columnconfigure((0, 1), weight=1, uniform="c")
        self.casillas = []
        for i, (var, texto) in enumerate(casillas):
            c = ctk.CTkCheckBox(marco_casillas, text=texto, variable=var)
            c.grid(row=i % 3, column=i // 3, sticky="w", padx=6, pady=3)
            self.casillas.append(c)
        self.chk_ocr, self.chk_ocr_preciso = self.casillas[0], self.casillas[1]
        self.chk_partir = self.casillas[2]

        fila = 4
        ctk.CTkLabel(self.marco_opc, text="Guardar en").grid(row=fila, column=0, sticky="w", padx=14, pady=(8, 12))
        self.lbl_salida = ctk.CTkLabel(self.marco_opc, text="", anchor="w", text_color=GRIS, wraplength=600, justify="left")
        self.lbl_salida.grid(row=fila, column=1, sticky="ew", padx=6, pady=(8, 12))
        ctk.CTkButton(self.marco_opc, text="Cambiar…", width=90, command=self._elegir_salida).grid(
            row=fila, column=2, sticky="e", padx=14, pady=(8, 12)
        )

        # Qué hacer ahora: aparece al terminar, con los pasos para la IA elegida
        self.ins = None
        self.marco_pasos = ctk.CTkFrame(cuerpo, corner_radius=12, border_width=2, border_color=COLORES["dividir"])
        self.marco_pasos.grid_columnconfigure(0, weight=1)
        cab_pasos = ctk.CTkFrame(self.marco_pasos, fg_color="transparent")
        cab_pasos.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 2))
        ctk.CTkLabel(cab_pasos, text="Qué hacer ahora con la carpeta", font=ctk.CTkFont(size=16, weight="bold")).pack(side="left")
        self.var_ia_pasos = ctk.StringVar(value=self.var_ia.get())
        ctk.CTkSegmentedButton(
            cab_pasos, values=nombres, variable=self.var_ia_pasos, command=lambda _v: self._mostrar_pasos()
        ).pack(side="right")
        self.lbl_estado_ia = ctk.CTkLabel(
            self.marco_pasos, text="", text_color="white", corner_radius=6, font=ctk.CTkFont(weight="bold")
        )
        self.lbl_estado_ia.grid(row=1, column=0, sticky="w", padx=14, pady=(4, 2))
        self.lbl_atajo = ctk.CTkLabel(self.marco_pasos, text="", text_color=GRIS, anchor="w", justify="left", wraplength=780)
        self.lista_pasos = ctk.CTkFrame(self.marco_pasos, fg_color="transparent")
        self.lista_pasos.grid(row=3, column=0, sticky="ew", padx=10, pady=(4, 0))
        self.lista_pasos.grid_columnconfigure(1, weight=1)
        botones_pasos = ctk.CTkFrame(self.marco_pasos, fg_color="transparent")
        botones_pasos.grid(row=4, column=0, sticky="w", padx=14, pady=(8, 14))
        self.btn_copiar = ctk.CTkButton(botones_pasos, text="Copiar primer mensaje", width=190, command=self._copiar_mensaje)
        self.btn_copiar.pack(side="left", padx=(0, 8))
        self.btn_abrir_ia = ctk.CTkButton(
            botones_pasos, text="Abrir la IA ↗", width=150, fg_color="transparent", border_width=1,
            text_color=("gray10", "gray90"), command=lambda: self.ins and self.ins.url and webbrowser.open(self.ins.url),
        )
        self.btn_abrir_ia.pack(side="left", padx=8)

        # Acción: fija abajo, fuera de la zona con desplazamiento, para que siempre se vea
        self.marco_acc = ctk.CTkFrame(self, fg_color="transparent")
        self.marco_acc.grid_columnconfigure(0, weight=1)
        self.btn_desarmar = ctk.CTkButton(
            self.marco_acc, text="Desarmar PDF", height=44, font=ctk.CTkFont(size=16, weight="bold"), command=self._boton_principal
        )
        self.btn_desarmar.grid(row=0, column=0, sticky="ew", padx=12, pady=(4, 8))
        self.barra = ctk.CTkProgressBar(self.marco_acc)
        self.barra.set(0)
        self.lbl_estado = ctk.CTkLabel(self.marco_acc, text="", text_color=GRIS, anchor="w", wraplength=780, justify="left")
        self.marco_fin = ctk.CTkFrame(self.marco_acc, fg_color="transparent")
        ctk.CTkButton(self.marco_fin, text="Abrir carpeta", command=lambda: self.resultado and _abrir(self.resultado.carpeta)).pack(
            side="left", padx=(12, 6)
        )
        ctk.CTkButton(
            self.marco_fin, text="Ver guía de uso", fg_color="transparent", border_width=1,
            text_color=("gray10", "gray90"), command=lambda: self.resultado and _abrir(self.resultado.carpeta / GUIA),
        ).pack(side="left", padx=6)

        # Pie
        pie = ctk.CTkFrame(self, fg_color="transparent")
        pie.grid(row=2, column=0, sticky="ew", padx=20, pady=(2, 8))
        self._firma(pie).pack(side="left", padx=(0, 14))
        self.lbl_pie = ctk.CTkLabel(pie, text=self._texto_pie(), text_color=GRIS, font=ctk.CTkFont(size=12))
        self.lbl_pie.pack(side="left")
        self.lbl_version = ctk.CTkLabel(pie, text="", text_color=COLORES["dividir"], font=ctk.CTkFont(size=12, underline=True), cursor="hand2")
        self.lbl_version.pack(side="right")

    def _firma(self, contenedor) -> ctk.CTkLabel:
        """Símbolo y nombre de Sotelo Industries. Usa el PNG nativo de Tk para no depender de Pillow."""
        modo = "oscuro" if ctk.get_appearance_mode() == "Dark" else "claro"
        ruta = recurso(f"datos/marca/sotelo_simbolo_{modo}.png")
        imagen = None
        if ruta.exists():
            try:
                imagen = tkinter.PhotoImage(master=self, file=str(ruta))  # 40 px de alto
                if ctk.ScalingTracker.get_window_scaling(self) < 1.75:
                    imagen = imagen.subsample(2)
            except tkinter.TclError:
                imagen = None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # aviso de CustomTkinter por no usar CTkImage
            firma = ctk.CTkLabel(
                contenedor, text="  Sotelo Industries" if imagen else "Sotelo Industries", image=imagen,
                compound="left", text_color=GRIS, font=ctk.CTkFont(size=12, weight="bold"),
            )
        firma.imagen = imagen  # Tk borra la imagen si nadie guarda una referencia
        return firma

    def _texto_pie(self) -> str:
        return f"{NOMBRE} {__version__} · Límites de las IAs revisados el {self.limites.get('actualizado', '?')}"

    def _poner_icono(self):
        ico = recurso("datos/icono.ico")
        if sys.platform == "win32" and ico.exists():
            # customtkinter pone su propio ícono a los 200 ms; el nuestro va después
            self.after(250, lambda: self.iconbitmap(str(ico)))

    # ------------------------------------------------------------------ selección
    def _elegir_pdf(self):
        if self.trabajando:
            return
        ruta = filedialog.askopenfilename(title="Elige un PDF", filetypes=[("PDF", "*.pdf"), ("Todos", "*.*")])
        if ruta:
            self._cargar(Path(ruta))

    def _al_soltar(self, evento):
        if self.trabajando:
            return
        archivos = [Path(a) for a in self.tk.splitlist(evento.data)]
        pdfs = [a for a in archivos if a.suffix.lower() == ".pdf"]
        if not pdfs:
            messagebox.showwarning(NOMBRE, "Eso no parece un PDF. Arrastra un archivo .pdf.")
            return
        if len(pdfs) > 1:
            messagebox.showinfo(NOMBRE, f"Por ahora se procesa un PDF a la vez. Tomo «{pdfs[0].name}».")
        self._cargar(pdfs[0])

    def _elegir_salida(self):
        carpeta = filedialog.askdirectory(title="¿Dónde guardar la carpeta desarmada?")
        if carpeta:
            self.carpeta_salida = Path(carpeta)
            self.lbl_salida.configure(text=str(self.carpeta_salida))

    def _cargar(self, ruta: Path):
        self.ruta = ruta
        self.diag = None
        self.resultado = None
        self.carpeta_salida = ruta.parent
        self.lbl_zona.configure(text=f"Revisando «{ruta.name}»…")
        for w in (self.marco_diag, self.marco_opc, self.marco_acc, self.marco_pasos):
            w.grid_remove()
        self._hilo(self._trabajo_diagnostico, ruta)

    # ------------------------------------------------------------------ trabajos en segundo plano
    def _hilo(self, funcion, *args):
        def envoltura():
            try:
                funcion(*args)
            except Cancelado:
                self.cola.put(("cancelado",))
            except Exception as e:  # noqa: BLE001
                self._registrar_error()
                self.cola.put(("error", str(e) or type(e).__name__))

        threading.Thread(target=envoltura, daemon=True).start()

    def _registrar_error(self):
        try:
            with (carpeta_usuario() / REGISTRO).open("a", encoding="utf-8") as f:
                f.write(traceback.format_exc() + "\n")
        except OSError:
            pass

    def _tareas_de_inicio(self):
        nuevos = actualizar_limites()
        if nuevos:
            self.cola.put(("limites", nuevos))
        version = buscar_version_nueva()
        if version:
            self.cola.put(("version", version))

    def _trabajo_diagnostico(self, ruta: Path):
        diag = diagnosticar(ruta, parametros_tokens=self.limites.get("tokens"))
        self.cola.put(("diagnostico", diag))

    def _trabajo_desarmar(self, opciones: Opciones, descargar_ocr: str | None):
        if descargar_ocr:
            try:
                ocr.descargar_idiomas(descargar_ocr, progreso=lambda m: self.cola.put(("progreso", 0, 1, m)))
            except Exception:  # noqa: BLE001
                self._registrar_error()
                opciones.extraccion.ocr = False
                self.cola.put(("aviso", "No se pudieron descargar los datos de OCR (¿sin internet?). Sigo sin OCR."))

        def progreso(hechas, total, mensaje):
            self.cola.put(("progreso", hechas, total, mensaje))

        res = desarmar(self.ruta, opciones, progreso=progreso, cancelar=self.evento_cancelar.is_set, diag=self.diag)
        self.cola.put(("listo", res))

    def _revisar_cola(self):
        try:
            while True:
                msg = self.cola.get_nowait()
                getattr(self, f"_msg_{msg[0]}")(*msg[1:])
        except queue.Empty:
            pass
        self.after(100, self._revisar_cola)

    # ------------------------------------------------------------------ mensajes de los hilos
    def _msg_diagnostico(self, diag):
        self.diag = diag
        self.lbl_zona.configure(text=f"📄 {diag.nombre}\n(arrastra otro PDF o haz clic para cambiarlo)")
        self._mostrar_diagnostico()
        n_visuales = len(diag.paginas_visuales)
        max_img = self.limites["ias"].get("claude", {}).get("pdf_paginas_con_imagenes", 100)
        self.var_partir.set(diag.paginas > max_img and n_visuales > 0)
        hay_escaneadas = bool(diag.escaneadas)
        estado = "normal" if hay_escaneadas else "disabled"
        self.chk_ocr.configure(
            state=estado, text="Leer páginas escaneadas (OCR)" if hay_escaneadas else "OCR (este PDF no tiene páginas escaneadas)"
        )
        self.chk_ocr_preciso.configure(state=estado)
        self.lbl_salida.configure(text=str(self.carpeta_salida))
        self._actualizar_tamano_parte()
        self.marco_diag.grid(row=2, column=0, sticky="ew", padx=12, pady=6)
        self.marco_opc.grid(row=3, column=0, sticky="ew", padx=12, pady=(6, 12))
        self.marco_acc.grid(row=1, column=0, sticky="ew", padx=8, pady=(6, 0))
        self.barra.grid_remove()
        self.lbl_estado.grid_remove()
        self.marco_fin.grid_remove()
        self.btn_desarmar.configure(text="Desarmar PDF", state="normal")

    def _mostrar_diagnostico(self):
        d = self.diag
        for fila in self.filas_veredicto:
            for w in fila:
                w.destroy()
        self.filas_veredicto = []
        self.lbl_archivo.configure(text=d.nombre)
        extra = ""
        if d.escaneadas:
            extra += f"\nPáginas escaneadas: {self._rangos(d.escaneadas)}"
        if d.con_graficos:
            extra += f"\nPáginas con gráficos o imágenes: {self._rangos(d.con_graficos)}"
        self.lbl_resumen.configure(text=d.resumen() + extra)
        self.lbl_tokens.configure(text=comparar_tokens(d, self.limites))
        for i, v in enumerate(evaluar(d, self.limites), start=3):
            insignia = ctk.CTkLabel(
                self.marco_diag, text=f"  {v.nombre}: {v.etiqueta}  ", fg_color=COLORES[v.estado],
                text_color="white", corner_radius=6, font=ctk.CTkFont(weight="bold"),
            )
            insignia.grid(row=i, column=0, sticky="nw", padx=(14, 8), pady=4)
            detalle = ctk.CTkLabel(self.marco_diag, text="\n".join(v.motivos), anchor="w", justify="left", wraplength=520)
            detalle.grid(row=i, column=1, sticky="ew", padx=(0, 14), pady=4)
            self.filas_veredicto.append((insignia, detalle))
        nota = ctk.CTkLabel(
            self.marco_diag,
            text="Aunque una IA diga «Listo», el paquete desarmado ayuda a citar páginas, revisar cifras y trabajar las tablas.",
            text_color=GRIS, anchor="w", justify="left", wraplength=780, font=ctk.CTkFont(size=12),
        )
        nota.grid(row=99, column=0, columnspan=2, sticky="ew", padx=14, pady=(4, 12))
        self.filas_veredicto.append((nota,))

    @staticmethod
    def _rangos(numeros: list[int], maximo: int = 12) -> str:
        grupos, inicio, previo = [], None, None
        for n in numeros:
            if inicio is None:
                inicio = previo = n
            elif n == previo + 1:
                previo = n
            else:
                grupos.append((inicio, previo))
                inicio = previo = n
        if inicio is not None:
            grupos.append((inicio, previo))
        textos = [f"{a}" if a == b else f"{a}–{b}" for a, b in grupos]
        if len(textos) > maximo:
            return ", ".join(textos[:maximo]) + f" y {len(textos) - maximo} grupos más"
        return ", ".join(textos)

    def _msg_progreso(self, hechas, total, mensaje):
        self.barra.set(hechas / total if total else 0)
        self.lbl_estado.configure(text=mensaje)

    def _msg_aviso(self, texto):
        messagebox.showwarning(NOMBRE, texto)

    def _msg_listo(self, res):
        self.resultado = res
        self._fin_trabajo()
        self.barra.set(1)
        partes = f"{len(res.partes)} partes" if len(res.partes) > 1 else "un solo archivo de texto"
        self.lbl_estado.configure(text=f"Listo: {res.carpeta}\nTexto en {partes}. Arriba están los pasos para subirlo a la IA.")
        self.marco_fin.grid(row=3, column=0, sticky="w", pady=(4, 4))
        self.var_ia_pasos.set(self.var_ia.get())  # empieza por la IA principal
        self._mostrar_pasos()
        self.marco_pasos.grid(row=4, column=0, sticky="ew", padx=12, pady=(0, 12))
        self.after(150, lambda: self.cuerpo._parent_canvas.yview_moveto(1.0))

    def _mostrar_pasos(self):
        if self.resultado is None:
            return
        nombre = self.var_ia_pasos.get()
        clave = next((k for k, v in self.ias.items() if v == nombre), "claude")
        self.ins = ins = instrucciones_de_resultado(self.resultado, clave, self.limites)
        veredicto = next((v for v in self.resultado.veredictos if v.ia == clave), None)
        if veredicto is not None:
            self.lbl_estado_ia.configure(text=f"  {ins.nombre}: {veredicto.etiqueta}  ", fg_color=COLORES[veredicto.estado])
        if ins.atajo:
            self.lbl_atajo.configure(text=ins.atajo)
            self.lbl_atajo.grid(row=2, column=0, sticky="ew", padx=14, pady=(2, 2))
        else:
            self.lbl_atajo.grid_remove()
        for w in self.lista_pasos.winfo_children():
            w.destroy()
        for i, paso in enumerate(ins.pasos, 1):
            ctk.CTkLabel(
                self.lista_pasos, text=str(i), width=26, height=26, corner_radius=13, fg_color=COLORES["dividir"],
                text_color="white", font=ctk.CTkFont(weight="bold"),
            ).grid(row=i, column=0, sticky="n", padx=(4, 10), pady=4)
            ctk.CTkLabel(self.lista_pasos, text=paso, anchor="w", justify="left", wraplength=740).grid(
                row=i, column=1, sticky="ew", pady=4
            )
        self.btn_copiar.configure(text="Copiar primer mensaje", state="normal" if ins.mensaje else "disabled")
        self.btn_abrir_ia.configure(text=f"Abrir {ins.nombre} ↗")

    def _copiar_mensaje(self):
        if not self.ins or not self.ins.mensaje:
            return
        self.clipboard_clear()
        self.clipboard_append(self.ins.mensaje)
        self.update()
        self.btn_copiar.configure(text="¡Copiado! Pégalo en la IA")
        self.after(2500, lambda: self.btn_copiar.configure(text="Copiar primer mensaje"))

    def _msg_cancelado(self):
        self._fin_trabajo()
        self.lbl_estado.configure(text="Cancelado. La carpeta quedó a medias; puedes borrarla.")

    def _msg_error(self, texto):
        self._fin_trabajo()
        if self.diag is None:
            self.lbl_zona.configure(text="Arrastra un PDF aquí o haz clic para elegirlo")
        messagebox.showerror(
            NOMBRE, f"Algo salió mal:\n\n{texto}\n\nEl detalle quedó en {carpeta_usuario() / REGISTRO}"
        )

    def _msg_limites(self, nuevos):
        self.limites = nuevos
        self.lbl_pie.configure(text=self._texto_pie() + " (actualizados)")
        if self.diag is not None and not self.trabajando:
            self._mostrar_diagnostico()
            self._actualizar_tamano_parte()

    def _msg_version(self, version):
        etiqueta, url = version
        self.lbl_version.configure(text=f"Hay una versión nueva ({etiqueta}): descargar")
        self.lbl_version.bind("<Button-1>", lambda _e: webbrowser.open(url))

    # ------------------------------------------------------------------ acción principal
    def _clave_ia(self) -> str:
        nombre = self.var_ia.get()
        return next((k for k, v in self.ias.items() if v == nombre), "claude")

    def _actualizar_tamano_parte(self):
        tope = tokens_por_parte(self._clave_ia(), self.limites)
        if self.diag is not None:
            texto = describir_partes(self.diag, tope)
        else:
            texto = f"Tope por parte: {_fmt(tope)} tokens."
        self.lbl_parte.configure(text=texto)

    def _boton_principal(self):
        if self.trabajando:
            self.evento_cancelar.set()
            self.btn_desarmar.configure(text="Cancelando…", state="disabled")
            return
        if self.diag is None:
            return
        calidad = "preciso" if self.var_ocr_preciso.get() else "rapido"
        usar_ocr = self.var_ocr.get() and bool(self.diag.escaneadas)
        descargar = None
        if usar_ocr and not ocr.hay_datos(calidad):
            mb = ocr.CALIDADES[calidad]["mb_aprox"]
            n = len(self.diag.escaneadas)
            si = messagebox.askyesno(
                NOMBRE,
                f"Para leer {'la página escaneada' if n == 1 else f'las {n} páginas escaneadas'} hay que descargar "
                f"una sola vez los datos de idioma español e inglés (≈{mb} MB) del repositorio oficial de "
                "Tesseract en GitHub.\n\n¿Descargarlos ahora?",
            )
            if si:
                descargar = calidad
            else:
                usar_ocr = False
        opciones = Opciones(
            carpeta_salida=self.carpeta_salida,
            ia_principal=self._clave_ia(),
            extension="txt" if self.var_formato.get() == ".txt" else "md",
            partir_pdf="si" if self.var_partir.get() else "no",
            extraccion=OpcionesExtraccion(
                ocr=usar_ocr,
                calidad_ocr=calidad,
                extraer_imagenes=self.var_imagenes.get(),
                paginas_como_imagen=self.var_paginas.get(),
                exportar_tablas=self.var_tablas.get(),
            ),
        )
        self.trabajando = True
        self.evento_cancelar.clear()
        self.btn_desarmar.configure(text="Cancelar")
        self.barra.set(0)
        self.barra.grid(row=1, column=0, sticky="ew", padx=12, pady=4)
        self.lbl_estado.configure(text="Empezando…")
        self.lbl_estado.grid(row=2, column=0, sticky="ew", padx=14, pady=4)
        self.marco_fin.grid_remove()
        self.marco_pasos.grid_remove()
        self._hilo(self._trabajo_desarmar, opciones, descargar)

    def _fin_trabajo(self):
        self.trabajando = False
        self.btn_desarmar.configure(text="Desarmar PDF", state="normal")


def _preparar_salida_estandar():
    """En el .exe sin consola, sys.stdout es None y algunas librerías fallan al escribir mensajes."""
    if sys.stdout is None or sys.stderr is None:
        nulo = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
        sys.stdout = sys.stdout or nulo
        sys.stderr = sys.stderr or nulo


def main(carga=None) -> int:
    """Abre la ventana. `carga` es la pantalla de carga (pantalla_de_carga.py), si ya se está mostrando."""
    _preparar_salida_estandar()
    ctk.set_appearance_mode("system")
    tema = recurso("datos/marca/tema.json")  # tema de Sotelo Industries
    ctk.set_default_color_theme(str(tema) if tema.exists() else "blue")
    app = App()
    if carga is not None:
        carga.entregar(app)
    if len(sys.argv) > 1 and Path(sys.argv[1]).suffix.lower() == ".pdf":
        app.after(300, lambda: app._cargar(Path(sys.argv[1])))
    app.mainloop()
    return 0
