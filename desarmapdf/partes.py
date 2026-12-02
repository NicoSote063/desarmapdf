"""División del documento en partes que respetan un tamaño máximo y, si se puede, los capítulos."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Parte:
    indice: int  # 1, 2, 3...
    inicio: int  # primera página (1-based)
    fin: int  # última página (incluida)
    peso: float  # tokens o páginas, según para qué se use
    secciones: list[str] = field(default_factory=list)

    @property
    def rango(self) -> str:
        return f"p{self.inicio:03d}-{self.fin:03d}"


def inicios_de_capitulo(toc: list[list], niveles: int = 2) -> set[int]:
    """Páginas donde empieza una sección del índice (hasta el nivel indicado)."""
    return {int(p) for nivel, _titulo, p in toc if nivel <= niveles and p and p > 0}


def dividir(pesos: list[float], maximo: float, cortes_preferidos: set[int] | None = None) -> list[tuple[int, int, float]]:
    """Agrupa páginas consecutivas en bloques de peso <= maximo.

    pesos[i] es el peso de la página i+1. Si un bloque se llena, se corta en el último inicio de
    capítulo dentro del bloque (si deja al menos un tercio del bloque); si no, en la página anterior.
    Devuelve [(primera, última, peso)] con páginas 1-based.
    """
    cortes = cortes_preferidos or set()
    bloques: list[tuple[int, int, float]] = []
    inicio, acumulado = 1, 0.0
    n = len(pesos)
    p = 1
    while p <= n:
        peso = pesos[p - 1]
        if acumulado > 0 and acumulado + peso > maximo:
            candidatos = [c for c in cortes if inicio < c <= p]
            corte = max(candidatos) if candidatos else p
            peso_antes = sum(pesos[inicio - 1:corte - 1])
            if candidatos and peso_antes < maximo / 3:
                corte = p  # el capítulo dejaría un bloque demasiado pequeño
                peso_antes = acumulado
            bloques.append((inicio, corte - 1, peso_antes))
            inicio = corte
            acumulado = sum(pesos[corte - 1:p - 1])
            continue  # vuelve a evaluar la página p con el bloque nuevo
        acumulado += peso
        p += 1
    if inicio <= n:
        bloques.append((inicio, n, acumulado))
    return bloques


def crear_partes(pesos: list[float], maximo: float, toc: list[list]) -> list[Parte]:
    bloques = dividir(pesos, maximo, inicios_de_capitulo(toc))
    partes = []
    for i, (a, b, peso) in enumerate(bloques, start=1):
        secciones = [t for nivel, t, p in toc if nivel == 1 and a <= p <= b]
        partes.append(Parte(i, a, b, peso, secciones))
    return partes
