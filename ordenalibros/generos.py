"""Deduce el género a partir de las etiquetas del libro o, si no hay, de su texto."""
from __future__ import annotations

import re
from collections import Counter

# (género, patrón para etiquetas, patrón para título/sinopsis/texto). El orden importa:
# lo específico va antes que lo general. Todo se compara en minúsculas y sin acentos.
_REGLAS = [
    ("Cómic y manga", r"comic|manga|graphic novel|novela grafica|manhwa|historieta", r"\bmanga\b|\bmanhwa\b|novela grafica"),
    ("Romance paranormal", r"paranormal romance|romance paranormal|romantic[ao] paranormal", r"vampir\w+|hombres? lobo|werewol\w+|licantrop\w+|cambiaformas|shifter|manada|\balfa\b"),
    ("Romance histórico", r"(historical romance|romance historico|romantic[ao] historic)", r"\bduque\b|\bduke\b|\bhighlander|\bregencia\b|\bvizconde|\blady\b"),
    ("Romance oscuro", r"dark romance|romance oscuro|mafia", r"\bmafia\b|dark romance|\bbratva\b|romance oscuro|\bcapo\b"),
    ("Erótica", r"erotic|erotismo", r"\berotic\w*|\bbdsm\b|\bsumisa\b"),
    ("Infantil", r"infantil|children|kids|cuentos? para ninos", r"cuentos? infantil\w*|para ninos"),
    ("Juvenil", r"juvenil|young adult|\bya\b|teen", r"\binstituto\b|adolescente\w*"),
    ("Ciencia ficción", r"ciencia ficcion|science fiction|sci-?fi|distop|dystop|cyberpunk|\bsf\b", r"nave espacial|spaceship|androide\w*|galaxia|galactic\w*|ciencia ficcion|distop\w+|planeta"),
    ("Terror", r"terror|horror", r"\bterror\b|\bhorror\b|\bespectro|\bdemoniac\w+|\bmacabr\w+"),
    ("Misterio y thriller", r"thriller|misterio|mystery|polici|crime|detective|suspense|intriga|novela negra|noir", r"\basesin\w+|\bdetective|\binspector\w*|\bcrimen|\bmurder\w*|\bthriller|\bcadaver"),
    ("Fantasía", r"fantas", r"\bmagia\b|\bmagic\b|\bdragon\w*|\bhechic\w+|\bbruj\w+|\belf[oa]s?\b|\breino\b|\bprofecia"),
    ("Novela histórica", r"novela historica|historical fiction|ficcion historica", r"novela historica"),
    ("Romance", r"romance|romantic|chick ?lit|love stor", r"\bromance\b|\bromantic\w+|enamor\w+|\bfalling in love|historia de amor|\bbes[oa]\w*"),
    ("Aventuras", r"aventura|adventure", r"\baventuras?\b|\bexpedicion"),
    ("Poesía", r"poesia|poetry|poema", r"\bpoemas?\b|\bpoesia\b|\bversos\b"),
    ("Teatro", r"teatro|drama\b|theat", r"\bacto primero\b|\bescena primera\b|obra de teatro"),
    ("Biografía y memorias", r"biogra|memoir|memorias", r"\bautobiogra\w+|\bbiografia|\bmemorias\b"),
    ("Autoayuda y desarrollo personal", r"autoayuda|self-?help|desarrollo personal|superacion|personal growth", r"autoayuda|autoestima|desarrollo personal|\bhabitos\b|self-help"),
    ("Psicología", r"psicolog|psycholog", r"psicolog\w+|\bterapia|\bpsychology"),
    ("Filosofía", r"filosof|philosoph", r"filosof\w+|\bmetafisica|\bphilosophy"),
    ("Religión y espiritualidad", r"religi|espiritual|spiritual|esoter|biblia|bible|new age|tarot", r"\besoteri\w+|\bespiritual\w*|\btarot\b|\bevangelio"),
    ("Salud y medicina", r"medicina|medical|salud|health|nutrici|anatom|fisiolog", r"\banatomia|\bfisiologia|\bdiagnostico|\bpaciente|\bnutricion"),
    ("Economía y empresa", r"econom|business|empresa|finan|marketing|negocio", r"\bmarketing\b|\binversion\w*|\bfinanzas|\beconomia"),
    ("Informática", r"informatic|computer|program|software|linux", r"\bpython\b|\bjavascript\b|\bprogramacion\b|\balgoritmo|\bsoftware\b|\blinux\b"),
    ("Ciencia y divulgación", r"ciencia|science|divulgaci|matemat|mathem|fisica|physics|biolog|quimic", r"\bmatematicas\b|\bfisica cuantica|\bcientific\w+|\bevolucion"),
    ("Cocina", r"cocina|cook|receta|gastronom", r"\brecetas?\b|\bingredientes\b"),
    ("Historia", r"historia\b|history", r"\bguerra civil\b|\bsiglo [xvi]+\b|\bimperio\b"),
    ("Política y sociedad", r"politic|sociolog|sociedad|social science|feminis", r"\bpolitica\b|\bcapitalismo|\bfeminis\w+|\bsociologia"),
    ("Relatos", r"relatos|cuentos|short stories", r"\brelatos\b|\bcuentos\b"),
    ("Ensayo", r"ensayo|essay|nonfiction|non-fiction|no ficcion", r"\bensayos?\b"),
    ("Narrativa", r"novela|narrativa|fiction|ficcion|literatur|general", r"(?!)"),
]
REGLAS = [(g, re.compile(a), re.compile(b)) for g, a, b in _REGLAS]
GENEROS = sorted(g for g, _, _ in REGLAS)
SIN = "Sin determinar"
GENERICOS = {"Narrativa", "Ensayo", "Relatos"}


def por_etiquetas(temas: list[str]) -> str | None:
    """Género según las etiquetas. Recibe texto ya en minúsculas y sin acentos."""
    c = Counter()
    for t in temas:
        for i, (g, r, _) in enumerate(REGLAS):
            if r.search(t):
                c[g] += 1
                break
    concretos = {g: n for g, n in c.items() if g not in GENERICOS} or c
    return max(concretos, key=concretos.get) if concretos else None


def por_texto(titulo: str, cuerpo: str) -> str | None:
    """Género según las palabras del título y el texto. Exige varias pistas distintas."""
    c = Counter()
    for g, _, r in REGLAS:
        puntos = 2 * len(set(r.findall(titulo))) + len(set(r.findall(cuerpo)))
        if puntos >= 3:
            c[g] = puntos
    if not c:
        return None
    (g, n), *resto = c.most_common(2)
    return g if not resto or n > resto[0][1] else None  # un empate no es una respuesta
