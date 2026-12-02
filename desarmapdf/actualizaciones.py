"""Busca si hay una versión nueva del programa publicada en GitHub (Releases)."""

from __future__ import annotations

import json
import re
import urllib.request

from . import REPO_GITHUB, __version__

URL_ULTIMA = f"https://api.github.com/repos/{REPO_GITHUB}/releases/latest"
URL_DESCARGAS = f"https://github.com/{REPO_GITHUB}/releases/latest"


def _tupla(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3]) or (0,)


def buscar_version_nueva(timeout: float = 5.0) -> tuple[str, str] | None:
    """Devuelve (versión, enlace de descarga) si hay una más nueva que la instalada; si no, None."""
    try:
        peticion = urllib.request.Request(
            URL_ULTIMA, headers={"User-Agent": "DesarmaPDF", "Accept": "application/vnd.github+json"}
        )
        with urllib.request.urlopen(peticion, timeout=timeout) as resp:
            datos = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    etiqueta = str(datos.get("tag_name", ""))
    if etiqueta and _tupla(etiqueta) > _tupla(__version__):
        return etiqueta, str(datos.get("html_url") or URL_DESCARGAS)
    return None
