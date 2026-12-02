"""
Nombres propios bien escritos: «MARIA JOSE DE LOS ANGELES» → «María José de los Ángeles».

Moodle imprime en el certificado el nombre tal como está guardado, y muchas listas llegan sin
tildes (el Registro Civil y los Excel suelen escribir «JIMENEZ», «GARCIA», «ANDRES»). Aquí se
ponen las tildes (y la «ñ») que la ortografía exige en nombres y apellidos comunes. Solo se tocan
las palabras de la lista que no traen ya una tilde: un nombre que no está en la lista se deja igual.
"""

from __future__ import annotations

import re
import unicodedata

# Partículas que van en minúscula salvo al inicio del nombre
PARTICLES = {"de", "del", "la", "las", "los", "y", "e", "da", "das", "do", "dos", "di", "van", "von", "der"}

_NAMES = """
José María Jesús Andrés Ángel Ángela Ángeles Angélica Mónica Verónica Bárbara Débora Raúl Saúl
Martín Agustín Joaquín Valentín Benjamín Efraín Fermín Germán Hernán Julián Sebastián Adrián
Damián Fabián Iván Rubén Belén Inés Ramón Simón Nicolás Tomás Matías Elías Tobías Jonás Moisés
Josué Rocío Lucía Sofía Darío Rosalía Héctor Víctor Néstor Félix Óscar César Aníbal Bolívar
Álvaro Cristóbal Lázaro Fátima Génesis Jazmín Noemí Nohemí Eloísa Asunción Concepción
Encarnación Anunciación Ezequías Isaías Zacarías Román León Colón Efrén Abdón Aarón Salomón
Dámaso Plácido Jerónimo Gerónimo Hipólito Leónidas Eliécer Teófilo Práxedes Melquíades
Fernán Ramiro Sonia
"""

_SURNAMES = """
Pérez López González Rodríguez Fernández Martínez Sánchez Ramírez Gómez Díaz Hernández Jiménez
Álvarez Gutiérrez Domínguez Vásquez Vázquez Velásquez Velázquez Benítez Suárez Núñez Ordóñez
Méndez Chávez Ibáñez Muñoz Yánez Quiñónez Márquez Báez Sáenz Sáez Cáceres Cárdenas Jácome Guzmán
Durán Beltrán Galán Millán Calderón Rincón Pinzón Obregón Girón Ocaña Peñafiel Cedeño Patiño
Montaño Bolaños Zúñiga Carreño Castañeda Avendaño Cañizares Viñán Baños García Garcés Valdés
Vélez Páez Ríos Ávila Álava Arévalo Bermúdez Enríquez Estévez Ferrín Gálvez Guamán Guerrón
Jarrín Mejía Narváez Pazmiño Peláez Plúas Rendón Solórzano Villacís Yépez Zárate Montúfar Chalén
Jordán Briceño Merchán Macías Alcívar Párraga Muñiz Galárraga Íñiguez Albán Simbaña Tituaña Tipán
Cobeña Rosero Logroño Toledo Peña
"""

# Válidas también sin tilde o con otra grafía: no se tocan aunque coincidan («Pena», «Rosero»…)
_SKIP = {"pena", "rosero", "toledo", "ramiro", "sonia"}
# «Jordan» como nombre (inglés) va sin tilde; como apellido es «Jordán»
_SURNAME_ONLY = {"jordan", "chalen"}
_MARKS = set("áéíóúü")


def _plain(word: str) -> str:
    """Minúsculas sin tildes ni ñ: la clave del diccionario."""
    return unicodedata.normalize("NFKD", word.lower()).encode("ascii", "ignore").decode()


def _build() -> dict[str, str]:
    table: dict[str, str] = {}
    for word in (_NAMES + _SURNAMES).split():
        key = _plain(word)
        if key not in _SKIP and word.lower() != key:
            table.setdefault(key, word.lower())
    return table


ACCENTS = _build()


def _match_case(model: str, word: str) -> str:
    if model.isupper():
        return word.upper()
    if model[:1].isupper():
        return word[:1].upper() + word[1:]
    return word


def _accent_word(word: str, surname: bool) -> str:
    key = _plain(word)
    fixed = ACCENTS.get(key)
    if not fixed or (key in _SURNAME_ONLY and not surname):
        return word
    if any(c in _MARKS for c in word.lower()):     # ya trae tilde: se respeta como la escribieron
        return word
    return _match_case(word, fixed)


def add_accents(text: str, surname: bool = False) -> str:
    """Pone las tildes que faltan sin cambiar mayúsculas: «MARIA JIMENEZ» → «MARÍA JIMÉNEZ»."""
    return re.sub(r"[^\W\d_]+", lambda m: _accent_word(m.group(0), surname), str(text or ""))


def _word(word: str, first: bool) -> str:
    if not word:
        return word
    lower = word.lower()
    if not first and lower in PARTICLES:
        return lower
    # Partes con guion o apóstrofo: «PÉREZ-LÓPEZ» → «Pérez-López», «D'ALESSANDRO» → «D'Alessandro»
    parts = re.split(r"([-'’])", lower)
    return "".join(p[:1].upper() + p[1:] if p not in "-'’" else p for p in parts)


def proper_name(text: str, surname: bool = False) -> str:
    """Mayúscula inicial y tildes: «MARIA JOSE PEREZ» → «María José Pérez»."""
    words = re.sub(r"\s+", " ", str(text or "")).strip().split(" ")
    return add_accents(" ".join(_word(w, i == 0) for i, w in enumerate(words) if w), surname)


def needs_fix(text: str, surname: bool = False) -> bool:
    """True si al nombre le faltan la mayúscula inicial o las tildes."""
    text = str(text or "").strip()
    return bool(text) and text != proper_name(text, surname)


def needs_accents(text: str, surname: bool = False) -> bool:
    text = str(text or "")
    return text != add_accents(text, surname)
