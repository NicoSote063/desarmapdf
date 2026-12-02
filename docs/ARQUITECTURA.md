# Arquitectura y decisiones

Este documento resume la investigación (diciembre de 2026) y por qué el programa funciona como funciona.

## 1. El problema real: "sube" no es lo mismo que "lo lee completo"

| IA | Límite de subida | Lo que no se ve a simple vista |
|---|---|---|
| Claude (claude.ai) | 500 MB, 1000 páginas, 20 archivos por chat | Solo mira imágenes/gráficas/escaneos en PDFs de **≤100 páginas**; en 101–1000 lee solo texto. En Proyectos: 30 MB por archivo y solo texto. Cada página cuesta 1.500–3.000 tokens de texto + hasta 1.568 de imagen. |
| ChatGPT | 512 MB por archivo | Tope de ~2 millones de tokens por documento (el resto se ignora). Con archivos grandes busca fragmentos en vez de leer todo. |
| Gemini (app) | 100 MB, 10 archivos por mensaje; API: 50 MB / 1000 páginas | Mira cada página como imagen (≈258 tokens por página), así que ve gráficas en todo el documento. |
| NotebookLM | 200 MB y 500.000 palabras por fuente, 50 fuentes | Busca en las fuentes para responder: bueno para documentos muy largos divididos en varias fuentes. |

Fuentes: [Claude: subir archivos](https://support.claude.com/en/articles/8241126-uploading-files-to-claude),
[Claude API: PDF](https://platform.claude.com/docs/en/build-with-claude/pdf-support),
[Gemini API: documentos](https://ai.google.dev/gemini-api/docs/document-processing),
[NotebookLM: preguntas frecuentes](https://support.google.com/notebooklm/answer/16269187).
Las cifras de ChatGPT y de la app de Gemini vienen de guías de terceros que citan las páginas oficiales;
conviene confirmarlas cuando se actualice `limites_ias.json`.

**Consecuencia de diseño:** el diagnóstico no compara solo MB y páginas: estima tokens (texto + imagen de
página), detecta páginas escaneadas y con gráficos, y da cuatro estados: *Listo*, *Sube con pérdidas*,
*Usar las partes* y *No sube*.

## 2. Formatos: qué conviene darle a la IA

| Formato | Ventajas | Desventajas | Uso en DesarmaPDF |
|---|---|---|---|
| PDF original | La IA ve el diseño, las gráficas y los escaneos (si no supera los límites) | Pesado en tokens; pierde lo visual en Claude sobre 100 págs. | Recomendado cuando el veredicto es *Listo*. Se parte en bloques de ≤100 págs. si hay contenido visual. |
| **Markdown (.md)** | Tan liviano como .txt, pero conserva títulos, listas, tablas y referencias a imágenes. Lo aceptan todas las IAs. | No incluye las imágenes en sí | Formato principal del texto |
| .txt | Máxima compatibilidad | Las tablas se desarman, se pierden los títulos | Opción para quien lo necesite (mismo contenido que el .md) |
| PNG/JPG | La IA "ve" la figura o la página escaneada | Cada imagen cuesta tokens | Figuras recortadas (`imagenes/`) y páginas completas (`paginas/`), para subir solo las que importan |
| CSV / XLSX | Las cifras quedan en celdas, sin columnas mezcladas | Solo tablas | `tablas/` |
| JSON | Ideal para programas y APIs | Poco legible | `manifiesto.json` |

Por qué una **carpeta "desarmada"** y no un solo archivo: permite subir solo lo necesario según la pregunta y
la IA, y que la IA sepa qué existe (el LEEME lista figuras, tablas y partes) para pedir lo que le falte.

Dos archivos de instrucciones con públicos distintos:

- `00_LEEME_PARA_LA_IA.md`: para la IA. Explica el formato, los marcadores `[[Página N]]` y las reglas
  (citar páginas, no inventar, advertir OCR y figuras). Incluye índice y mapa de partes.
- `GUIA_DE_USO.md`: para la persona. Veredicto por IA y qué subir.

## 3. Librería de extracción

| Opción | Calidad | Peso / velocidad | Licencia | Decisión |
|---|---|---|---|---|
| **PyMuPDF 2.x (pymupdf4llm con Layout)** | Muy buena en PDFs digitales: orden de lectura, títulos, tablas, figuras, encabezados/pies | ~200 MB instalado, ~0,3–0,5 s/página en CPU | AGPL-3.0 | **Elegida** |
| Docling (IBM) | Excelente en tablas complejas y escaneos | Muy pesado (PyTorch, GB), lento en CPU | MIT | Posible "modo alta calidad" futuro |
| Marker | Muy buena | Pesado, pensado para GPU | GPL + términos de los modelos | Descartada |
| MinerU | La mejor en artículos con fórmulas | Pesado, GPU | AGPL | Descartada para la v1 |
| MarkItDown | Débil en PDF (tablas desarmadas) | Liviano | MIT | Descartada |

Referencias: [comparativa de conversores PDF→Markdown](https://github.com/pdfmarkdownapp/pdf-to-markdown-benchmark),
[READoc](https://arxiv.org/pdf/2409.05137), [PyMuPDF4LLM con Layout](https://artifex.com/blog/introducing-the-new-pymupdf4llm-now-including-layout).

Detalles de implementación:

- Se procesa por tandas de 8 páginas (avance y cancelar). Como el nivel de los títulos depende del tamaño
  de letra en todo el documento, los niveles `#`/`##` se recalculan al final con todas las tandas.
- Las figuras se recortan de la página renderizada (sirve igual para imágenes y para gráficas vectoriales);
  las repetidas (logos) se guardan una vez.
- Una figura que ocupa más del 60 % de la página se guarda como página completa.

## 4. OCR

- PyMuPDF trae **Tesseract integrado**: no hay que instalar Tesseract, solo los datos de idioma
  (`spa` + `eng`), que el programa descarga la primera vez.
- Dos calidades: `tessdata_fast` (~3 s/página) y `tessdata_best` (~9 s/página, mejor con cifras).
- Tesseract no abre rutas con tildes o eñes (p. ej. `C:\Users\Nicolás`): se usa el nombre corto 8.3 de
  Windows, o `C:\ProgramData\DesarmaPDF` si no existe.
- La página escaneada siempre se guarda también como imagen, para verificar cifras.

## 5. Actualizaciones

- **Límites de las IAs**: `desarmapdf/datos/limites_ias.json` se descarga desde la rama `main` al abrir el
  programa (si su fecha `actualizado` es más nueva). Se actualizan sin publicar versión.
- **Programa**: la acción `publicar.yml` crea el `.exe` al subir una etiqueta `vX.Y.Z`; el programa consulta
  GitHub Releases y avisa si hay una versión nueva.

## 6. Ideas para versiones siguientes

- Enviar el paquete directamente a la API de Claude con preguntas y respuestas citadas (Files API).
- Procesar varios PDFs a la vez y otros formatos (EPUB, XPS e imágenes ya los abre PyMuPDF; DOCX/PPTX).
- Describir automáticamente cada figura con una IA y poner la descripción en el texto.
- "Modo alta calidad" con Docling para tablas complejas.
- Perfiles por tipo de trabajo (lectura, datos, visual) que elijan solos qué generar.
- Una acción programada que revise las páginas de límites de las IAs y abra un aviso si cambian.
