# DesarmaPDF

Prepara PDFs largos para analizarlos con IAs: **Claude, ChatGPT, Gemini y NotebookLM**.

Arrastras un PDF y el programa te dice si cada IA lo puede recibir tal cual. Si no puede (o si lo recibiría
"con pérdidas"), lo **desarma** en una carpeta con el texto limpio en Markdown, el documento dividido en partes,
las figuras, las páginas escaneadas como imagen, las tablas en CSV/Excel y una guía de qué subir a cada IA.

![Ícono](desarmapdf/datos/icono.png)

## Por qué no basta con mirar el tamaño del archivo

Los límites de subida no son el único problema; muchas veces la IA **acepta el PDF pero no lo lee completo**:

- **Claude** acepta PDFs de hasta 1000 páginas, pero solo mira las imágenes, gráficas y páginas escaneadas
  si el PDF tiene **100 páginas o menos**. Por encima de eso lee solo el texto y no avisa.
- **ChatGPT** ignora lo que pase de ~2 millones de tokens por documento y, con archivos grandes, busca
  fragmentos en vez de leer todo.
- Un PDF denso puede caber en MB pero **no caber en la conversación** (contexto): cada página son
  1.500–3.000 tokens de texto, más la imagen de la página.

DesarmaPDF calcula todo eso por IA y genera lo necesario para que no se pierda nada.

## Descargar y usar

1. Ve a [Releases](https://github.com/NicoSote063/desarmapdf/releases/latest) y descarga
   `DesarmaPDF-vX.Y.Z-windows.zip`.
2. Descomprímelo donde quieras y abre `DesarmaPDF\DesarmaPDF.exe`.
   - Si Windows muestra «Windows protegió su PC»: **Más información → Ejecutar de todas formas**
     (el programa no está firmado digitalmente).
3. Arrastra un PDF a la ventana (o haz clic para elegirlo), revisa el diagnóstico y pulsa **Desarmar PDF**.
4. Al terminar, abajo aparece **«Qué hacer ahora con la carpeta»**: elige la IA y sigue los pasos (qué archivos
   adjuntar, con sus nombres reales). El botón **Copiar primer mensaje** te da el texto para pegar en la IA.
   Los mismos pasos quedan en `GUIA_DE_USO.md`, dentro de la carpeta generada.

El programa avisa cuando hay una versión nueva y descarga solo los límites actualizados de las IAs.

## Qué genera

```
MiDocumento_para_IA/
├── 00_LEEME_PARA_LA_IA.md      ← instrucciones, ficha, índice y mapa de partes. Súbelo siempre junto al texto.
├── 01_documento_completo.md    ← todo el texto, con marcadores [[Página N]] para citar páginas
├── GUIA_DE_USO.md              ← para ti: veredicto por IA y qué subir
├── partes/                     ← el texto dividido por capítulos y tamaño (si hace falta)
│   └── parte_01_de_04_p001-033.md …
├── imagenes/                   ← figuras y gráficas recortadas (p031_01.png …)
├── paginas/                    ← páginas escaneadas o muy gráficas, completas (p025.jpg …)
├── tablas/                     ← cada tabla en CSV + todas en tablas.xlsx
├── pdf_partes/                 ← el PDF original en bloques de ≤100 páginas (Claude sí ve sus imágenes)
└── manifiesto.json             ← todo lo anterior en formato para programas
```

Detalles del texto:

- Se quitan los **encabezados y pies de página repetidos** (detectados por un modelo de diseño de página).
- Los títulos quedan como `#`, `##`… y las tablas como tablas Markdown.
- Las figuras quedan referenciadas en su lugar: `![Imagen p031_01.png — Figura 1. …](imagenes/p031_01.png)`,
  así la IA sabe qué archivo pedirte si necesita verla.
- Las páginas escaneadas se leen con **OCR** (español + inglés) y se marcan para verificar cifras.

## ¿Qué subir según lo que quieres hacer?

| Objetivo | Qué subir |
|---|---|
| Resumir, preguntar, analizar texto (informes, normas, contratos) | `00_LEEME…` + `01_documento_completo` (o las partes si no cabe) |
| Trabajar con cifras y tablas | Lo anterior + `tablas/tablas.xlsx` o los CSV de las tablas que importan |
| Revisar gráficas, planos o escaneos | Las imágenes de `imagenes/` o `paginas/` de las páginas que importan, o un bloque de `pdf_partes/` |
| Consultar el documento muchas veces | Un **Proyecto** de Claude / ChatGPT, o un cuaderno de **NotebookLM** con cada parte como fuente |

Más detalle sobre formatos y decisiones en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

## Línea de comandos

```
DesarmaPDF.exe --cli "C:\ruta\documento.pdf" [--diagnostico] [--ia claude|chatgpt|gemini|notebooklm]
               [--tokens-por-parte 60000] [--txt] [--sin-ocr] [--ocr-preciso] [--sin-imagenes]
               [--sin-paginas] [--sin-tablas] [--partir-pdf auto|si|no] [--salida CARPETA]
```

Desde el código fuente: `python -m desarmapdf documento.pdf [opciones]`.

## Límites de las IAs

Están en [`desarmapdf/datos/limites_ias.json`](desarmapdf/datos/limites_ias.json), con la fuente y la fecha de
verificación de cada uno. Al abrir, el programa descarga la versión de la rama `main` si es más nueva, así que
**para actualizar los límites basta con editar ese archivo, cambiar `"actualizado"` y subirlo a GitHub**.

## OCR

PyMuPDF trae el motor Tesseract incluido; solo faltan los datos de idioma. La primera vez que un PDF tiene
páginas escaneadas, el programa ofrece descargarlos (~6 MB en modo rápido, ~29 MB en modo preciso) del
repositorio oficial [tesseract-ocr](https://github.com/tesseract-ocr) y los guarda en
`%LOCALAPPDATA%\DesarmaPDF`.

## Desarrollo

Requiere Python 3.11 o más nuevo. **Crea el entorno virtual fuera de Google Drive** (son miles de archivos):

```powershell
python -m venv $HOME\.venvs\desarmapdf
& $HOME\.venvs\desarmapdf\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m desarmapdf             # abre la ventana
python -m pytest -q              # pruebas (crean sus propios PDFs de prueba)
pyinstaller DesarmaPDF.spec --noconfirm --distpath $env:TEMP\desarmapdf-dist --workpath $env:TEMP\desarmapdf-build
```

Estructura:

| Archivo | Qué hace |
|---|---|
| `desarmapdf/diagnostico.py` | Revisión rápida: páginas, tamaño, tokens, páginas escaneadas o con gráficos |
| `desarmapdf/limites.py` | Límites de cada IA y veredicto («Listo», «Con pérdidas», «Usar las partes», «No sube») |
| `desarmapdf/extraccion.py` | Texto Markdown por página, figuras, tablas, páginas como imagen, OCR |
| `desarmapdf/partes.py` | División por tamaño respetando capítulos |
| `desarmapdf/paquete.py` | Arma la carpeta: LEEME, guía, partes, tablas, PDF partido, manifiesto |
| `desarmapdf/gui.py` / `cli.py` | Ventana y línea de comandos |
| `desarmapdf/pantalla_de_carga.py` | Logo de Sotelo Industries mientras el programa arranca |
| `desarmapdf/ocr.py` | Descarga y activación de los datos de idioma de Tesseract |
| `desarmapdf/actualizaciones.py` | Aviso de versión nueva (GitHub Releases) |

### Publicar una versión nueva

1. Cambia `__version__` en `desarmapdf/__init__.py` (por ejemplo `0.2.0`) y escribe las novedades en una
   sección `## v0.2.0` de [CHANGELOG.md](CHANGELOG.md): esa sección será la nota de la versión.
2. Haz commit, crea la etiqueta y súbela:
   ```powershell
   git tag v0.2.0
   git push origin main v0.2.0
   ```
3. La acción **Publicar versión** prueba, crea el `.exe` y lo publica en Releases. Los programas instalados
   avisarán de la versión nueva.

## Licencia

[AGPL-3.0](LICENSE), la misma licencia de [PyMuPDF](https://github.com/pymupdf/PyMuPDF), la librería principal.

---

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/marca/sotelo-logo-oscuro.png">
    <img src="docs/marca/sotelo-logo-claro.png" alt="Sotelo Industries" width="240">
  </picture>
  <br>
  <sub>Una herramienta de Sotelo Industries</sub>
</p>
