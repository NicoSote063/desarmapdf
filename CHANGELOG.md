# Novedades

Cada sección `## vX.Y.Z` se usa como nota de la versión al publicarla en GitHub Releases.

## v0.1.3 — 2026-12-03

- **«Qué hacer ahora con la carpeta».** Al terminar de desarmar, la ventana muestra los pasos para subir el
  paquete a la IA que elijas (Claude, ChatGPT, Gemini o NotebookLM), con los nombres reales de tus archivos:
  si basta el texto completo o hay que usar partes, cuándo adjuntar imágenes o tablas, y si el PDF original ya
  sirve tal cual. Incluye botones para copiar el primer mensaje sugerido y abrir la IA.
- La guía de uso y la línea de comandos muestran esos mismos pasos.
- **Ícono con la insignia de Sotelo Industries** en la esquina, igual que en Cabina DC-9.

## v0.1.2 — 2026-12-03

- **Pantalla de carga** con el logo de Sotelo Industries mientras el programa arranca, en lugar de
  esperar sin ver nada hasta que aparece la ventana.

## v0.1.1 — 2026-12-03

- **Tokens más claros en el diagnóstico.** Ahora compara lo que cuesta el texto del paquete (.md) con lo que
  cuesta subir el PDF original a Claude, que además de leer el texto mira cada página como imagen.
- **Páginas por parte según el PDF real.** El tamaño de las partes se calcula con la densidad de cada documento
  (antes usaba un promedio fijo de 1.500 tokens por página) y avisa cuando el PDF cabe en una sola parte y no
  se va a dividir. La guía de uso incluye esa misma información.
- **Línea de comandos:** `DesarmaPDF.exe --cli … > archivo.txt` ya guarda la salida en el archivo.
- **Marca Sotelo Industries:** colores de la ventana, firma en el pie, propiedades del .exe (compañía, versión,
  copyright) y firma en la guía y el manifiesto.

## v0.1.0 — 2026-12-02

- Primera versión: diagnóstico por IA (Claude, ChatGPT, Gemini, NotebookLM), carpeta desarmada con texto
  Markdown, partes, figuras, páginas como imagen, tablas CSV/Excel, OCR y guía de uso.
