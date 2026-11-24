"""Nombres propios con mayúscula inicial: «MARÍA JOSÉ DE LOS ÁNGELES» → «María José de los Ángeles»."""

from __future__ import annotations

import re

# Partículas que van en minúscula salvo al inicio del nombre
PARTICLES = {"de", "del", "la", "las", "los", "y", "e", "da", "das", "do", "dos", "di", "van", "von", "der"}


def _word(word: str, first: bool) -> str:
    if not word:
        return word
    lower = word.lower()
    if not first and lower in PARTICLES:
        return lower
    # Partes con guion o apóstrofo: «PÉREZ-LÓPEZ» → «Pérez-López», «D'ALESSANDRO» → «D'Alessandro»
    parts = re.split(r"([-'’])", lower)
    return "".join(p[:1].upper() + p[1:] if p not in "-'’" else p for p in parts)


def proper_name(text: str) -> str:
    words = re.sub(r"\s+", " ", str(text or "")).strip().split(" ")
    return " ".join(_word(w, i == 0) for i, w in enumerate(words) if w)


def needs_fix(text: str) -> bool:
    """True si el nombre no está escrito con mayúscula inicial (p. ej. TODO EN MAYÚSCULAS)."""
    text = str(text or "").strip()
    return bool(text) and text != proper_name(text)
