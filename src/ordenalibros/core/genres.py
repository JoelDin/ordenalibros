"""Works out the genre from a book's tags or, without tags, from its blurb and first pages."""

from __future__ import annotations

import re
from collections import Counter

from .model import Confidence
from .text import plain

# (genre, weight, pattern for one tag). First match wins, so specific rules go before general ones.
# Tags arrive in lower case without accents. A heavier weight wins when a book has several tags.
_TAGS = [
    (
        "Comics & manga",
        4,
        r"\bcomics?\b|\bmanga\b|graphic novel|novela grafica|manhwa|historieta|tebeo|bande dessinee|fumett|"
        r"quadrinhos|banda desenhada",
    ),
    (
        "Paranormal romance",
        3,
        r"(paranormal|vampir\w*|shifter|werewol\w*).{0,12}(romance|romantic)|(romance|romantic\w).{0,4}"
        r"(paranormal|vampir)|love sf",
    ),
    (
        "Historical romance",
        3,
        r"(historic\w*|regency|victorian).{0,4}(romance|romantic\w)|(romance|romantic\w).{0,4}"
        r"(historic|regencia|regency)|historische liebes|love history",
    ),
    ("Dark romance", 3, r"dark romance|romance oscuro|romance dark|mafia romance"),
    ("Erotica", 2.5, r"\berot|\bbdsm\b|love erotica"),
    (
        "Children",
        3,
        r"\binfantil|\binfantis|\bchild|\bkids?\b|\bjuvenile\b|para ninos|jeunesse|kinderbuch|\bkinder\b|"
        r"per bambini|\bragazzi\b|picture book",
    ),
    (
        "Young adult",
        1.5,
        r"\bjuvenil|\bjuvenis|young adult|\bya\b|\bteens?\b|\bteenage|jugendbuch|\bjugend|jeune adulte|"
        r"\badolescen",
    ),
    (
        "Science fiction",
        2.2,
        r"ciencia[ -]?ficcio|cienza ?ficcion|ciencia ficcao|science[ -]?fiction|\bsci-?fi\b|\bsf\b|"
        r"\bdistop|\bdystop|cyberpunk|steampunk|space opera|fantascien|ficcao cientifica|\bfc\b",
    ),
    ("Horror", 2.1, r"\bterror\b|\bhorror|\bepouvante|\borrore|\bgotic|\bgothic"),
    (
        "Mystery & thriller",
        2,
        r"thriller|misterio|mystery|mysteries|\bpolic[iy](a|e)[clr]|polizie|\bcrime\b|\bcrimen|detectiv|"
        r"suspens|intriga|novela negra|\bnoir\b|\bkrimi|\bpolar\b|\bgiallo|\bespionaje|\bespionage|\bspy\b|"
        r"\bdet\b|\bnegra\b",
    ),
    (
        "Fantasy",
        2,
        r"\bfantas|\bfantast|sword (and|&) sorcery|\bmagia\b|\bmagic\b|cuentos? de hadas|fairy tales?|marchen",
    ),
    (
        "Historical fiction",
        2,
        r"(novel[ao]|romanzo|ficcion|ficcao|narrativa|roman|novel.la) (historic|storic)|historical "
        r"(fiction|novel)|historischer? roman|roman historique|prose history",
    ),
    (
        "Romance",
        2,
        r"\bromance|\bromantic|chick ?-?lit|love stor|historias? de amor|\brosa\b|liebesroman|roman d.amour|"
        r"\bromantasy|new adult|^love\b|\bamor\b",
    ),
    ("Adventure", 1.7, r"\baventur|\badventur|\bavventur|\babenteuer|\bwestern"),
    ("Poetry", 2.5, r"\bpoesi|\bpoetr|\bpoem|\bpoetic|\blyrik\b|\bgedichte"),
    ("Plays", 2.5, r"\bteatr|\btheat|\bplays?\b|\bdramaturg"),
    ("Biography & memoir", 2.3, r"biogra|\bmemoirs?\b|\bmemorias\b|\bmemorie\b|\bdiar(y|ies|ios?)\b|nonf biography"),
    (
        "Self-help",
        2.3,
        r"autoayuda|autoajuda|auto-?aiuto|self[- ]?help|desarrollo personal|\bsuperacion\b|personal "
        r"(growth|development)|developpement personnel|crecimiento personal|productivi|ratgeber",
    ),
    ("Humor", 2.1, r"\bhumou?r|\bcomed(y|ia)|\bsatir"),
    ("Psychology", 2.2, r"\bpsicolog|\bpsycholog|\bpsiquiatr|\bpsychiatr|\bpsicoan"),
    ("Philosophy", 2.2, r"\bfilosof|\bphilosoph"),
    (
        "Religion & spirituality",
        2.1,
        r"\breligi|\bespiritual|\bspiritual|\besoter|\bbiblia\b|\bbible|new age|\btarot|"
        r"mind (&|and) spirit|\btheolog|\bteolog|\bocult|\bchristian",
    ),
    (
        "Health & medicine",
        2.1,
        r"\bmedicin|\bmedical|\bmedizin|\bsalud\b|\bsaude\b|\bhealth|\bsante\b|\bsalute\b|\bnutri|"
        r"\banatom|\bfisiolog|\benfermer|\bnursing",
    ),
    (
        "Business & economics",
        2.1,
        r"\beconom|\bbusiness|\bempresa|\bfinan|\bmarketing|\bnegoci|\bwirtschaft|\bmanagement",
    ),
    ("Computing", 2.2, r"\binformati[ck]|\bcomput|\bprogram(ming|acion|acao)|\bsoftware|\blinux|\binternet\b"),
    ("Law", 2.1, r"^law$|\bderecho\b|\blegislacion|\bjuridic|^diritto$|^direito$|^droit$|^recht$"),
    (
        "Cooking",
        2.2,
        r"\bcocina|\bcook|\brecetas?\b|\bgastronom|\bculinar|^cuisine$|^cucina$|\bkochen|\bkochbuch|^food",
    ),
    ("Travel", 1.9, r"\bviajes?\b|\btravel|\bvoyages?\b|\bviaggi|\bviagens|\breise"),
    (
        "Art & design",
        1.9,
        r"^arte?s?\b|\bfine arts?|\barquitect|\barchitect|\bfotograf|\bphotograph|\bmusi[ck]|\bcine\b|"
        r"\bcinema|\bdesign|\bdiseno|performing arts|\bpintura|^kunst",
    ),
    (
        "Education & reference",
        1.8,
        r"\beducaci?|\bpedagog|\breference\b|\bdiccionari|\bdictionar|\benciclop|\bencyclop|study aids|"
        r"foreign language|language arts|\bidiomas\b|\blinguistic|\bgramatica|\bgrammar|textbook",
    ),
    (
        "Politics & society",
        2,
        r"\bpoliti[cktq]|\bsociolog|\bsociedad|social science|ciencias sociales|\bfeminis|\bantropolog|"
        r"\banthropolog|\bperiodismo|\bjournalis|current events|\bsociety",
    ),
    (
        "Science",
        1.9,
        r"\bcienci|\bscien[cz]|\bdivulgacio|\bmat(h?)ema|\bmaths?\b|\bfisica|\bphysi[ck]|\bbiolog|\bquimic|"
        r"\bchemi|\bastronom|\bnatur(e|aleza)\b|\becolog|\btechnolog|\btecnolog|\bingenier|\bengineer|"
        r"\bwissenschaft",
    ),
    (
        "Hobbies & lifestyle",
        1.7,
        r"\bsports?\b|\bdeportes?|\bcrafts|\bhobb|\bgardening|\bjardiner|\bmanualidades|\bpets\b|"
        r"family (&|and)|\blifestyle|house (&|and) home|\bgames\b|\bjuegos\b",
    ),
    (
        "History",
        1.9,
        r"\bhistoria\b(?! d)|\bhistory|\bhistoire\b|\bstoria\b|\bgeschichte\b|historia (de|del|da)\b(?! amor)|"
        r"\bmilitary\b|\barqueolog|\barchaeolog",
    ),
    ("Classics", 1.2, r"\bclasic|\bclassic|\bklassik"),
    (
        "Short stories",
        1.1,
        r"\brelatos?|\bcuentos?\b|\bcontos?\b|short stor|\bracconti|\bnouvelles\b|kurzgeschicht|\bcontes?\b",
    ),
    (
        "Essays & nonfiction",
        1,
        r"\bensayo|\bensaio|\bessa[iy]|\bsaggi|non-?fiction|no ficcion|literary c|\bsachbuch|"
        r"critica literaria",
    ),
    (
        "Fiction",
        0.5,
        r"\bnovel|\bnarrativ|\bfiction|\bficcio|\bficcao|\bliteratur|^romanz[oi]$|^roman$|^romans$|^drama|^prose\b|"
        r"\bbelletristik|\bromances? contemporaneos?",
    ),
]
_TAGS = [(g, w, re.compile(p)) for g, w, p in _TAGS]
GENRES = sorted(g for g, _, _ in _TAGS)
GENERIC = {"Fiction", "Essays & nonfiction", "Short stories", "Classics", "Young adult"}

# Adjectives that qualify another tag: «Fiction / Romance / Historical».
_HISTORICAL = re.compile(r"^(historic(al|[oa]s?)|historique|historisch\w*|storic[oa]|regency|victorian|medieval)\b")
_PARANORMAL = re.compile(r"^(paranormal\w*|vampir\w*|vampires?|shifters?|werewol\w*|sobrenatural|supernatural)$")
_DARK = re.compile(r"^(dark|oscuro|mafia|bratva)$")
_LOVE = {"Romance", "Paranormal romance", "Historical romance", "Dark romance"}


def from_tags(tags: list[str]) -> tuple[str, Confidence]:
    """Genre and confidence from tags in any of the usual shapes: one per item, «A; B; C» or BISAC «A / B / C»."""
    scores: Counter = Counter()
    historical = paranormal = dark = False
    parts = []
    for tag in tags:
        tag = plain(tag).replace("_", " ").strip()
        tag = re.sub(r"^sf (?=fantasy|horror)", "", tag)  # codes of the FB2 format
        if re.match(r"drama\s*/", tag):  # in BISAC «Drama» means plays; elsewhere it is just a sad novel
            tag = "theatre"
        parts += [p.strip(" .#*") for p in re.split(r"[;,/|>\n•·»]+|\s+-+\s+|--", tag)]
    for part in dict.fromkeys(p for p in parts if p):
        historical |= bool(_HISTORICAL.match(part))
        paranormal |= bool(_PARANORMAL.match(part))
        dark |= bool(_DARK.match(part))
        for genre, weight, rule in _TAGS:
            if rule.search(part):
                scores[genre] += weight
                break
    if scores.keys() & _LOVE:
        if historical or "Historical fiction" in scores:
            return "Historical romance", Confidence.HIGH
        if paranormal:
            return "Paranormal romance", Confidence.HIGH
        if dark and "Erotica" not in scores:
            return "Dark romance", Confidence.HIGH
    elif historical and scores.keys() <= {"Fiction", "Classics", "Adventure", "Young adult"}:
        return "Historical fiction", Confidence.HIGH
    elif paranormal and scores.keys() <= {"Fiction", "Young adult"}:
        return "Fantasy", Confidence.MEDIUM
    if not scores:
        return "", Confidence.NONE
    genre = max(scores, key=scores.get)  # the first one listed wins a tie
    return genre, Confidence.MEDIUM if genre in GENERIC else Confidence.HIGH


# Statements about the book itself: one is enough.
_SAYS = [
    (g, re.compile(p))
    for g, p in [
        (
            "Science fiction",
            r"(novela|obra|literatura|clasico) de ciencia ficcion|science fiction (novel|classic|story)",
        ),
        (
            "Fantasy",
            r"literatura fantastica|(novela|saga|trilogia|serie) (de fantasia|fantastica)|"
            r"fantasy (novel|series|epic|saga)|"
            r"fantasia epica|epic fantasy",
        ),
        ("Historical fiction", r"(gran |una )?novela historica|historical novel"),
        (
            "Mystery & thriller",
            r"novela (negra|policiaca|policial|de misterio|de intriga)|(psychological|crime) thriller|"
            r"thriller psicologico|(crime|detective|mystery) novel|\bun thriller\b|\ba thriller\b",
        ),
        ("Dark romance", r"dark romance|romance oscuro"),
        ("Erotica", r"(novela|literatura|romance|trilogia|saga) erotic[ao]|erotic (novel|romance)"),
        ("Horror", r"novela de terror|(relatos|cuentos) de terror|horror (novel|story|stories)"),
        ("Romance", r"novela romantica|comedia romantica|romantic comedy|romance novel"),
        ("Children", r"literatura infantil|cuentos? infantil(es)?|cuentos? para ninos"),
        ("Young adult", r"literatura juvenil|novela juvenil|young adult novel"),
        ("Self-help", r"libro de autoayuda|self-help book"),
        (
            "Education & reference",
            r"diccionario (de la lengua|de ingles|de espanol|espanol|visual)|dictionary of|english dictionary",
        ),
        ("Poetry", r"\bpoemario\b|antologia poetica|collection of poe(ms|try)"),
    ]
]

# Clues: several different ones are needed, because any novel may mention a murder or a kiss.
_CLUES = [
    (g, re.compile(p))
    for g, p in [
        (
            "Paranormal romance",
            r"\bvampir\w+|\bhombres? lobo|\bwerewol\w+|\blicantrop\w+|\bcambiaformas|\bshifters?\b|\bmanada\b|"
            r"\balfa\b|\bfated mate",
        ),
        (
            "Historical romance",
            r"\bduque\b|\bduke\b|\bhighlander|\bvizconde|\bviscount|\bmarques\b|\bdebutante\b|\bcortejo\b",
        ),
        ("Dark romance", r"\bmafia\b|\bmafios\w+|\bbratva\b|\bcapo\b|\bsecuestr\w+|\bobsesion"),
        ("Erotica", r"\berotic\w*|\bbdsm\b|\bsumis[ao]\b|\bplacer\b|\blujuri\w+|\bdeseo\b|\borgasm\w*"),
        (
            "Science fiction",
            r"\bnave espacial|\bspaceship|\bandroides?\b|\bandroids?\b|\bgalaxi\w+|\bgalactic\w*|\bdistop\w+|"
            r"\binterestelar|\binterstellar|\bplanetas?\b|\bplanets?\b|\brobots?\b|\balienigen\w+|\baliens?\b",
        ),
        ("Horror", r"\bterror\b|\bhorror\b|\bespectr\w+|\bdemoniac\w+|\bmacabr\w+|\bhaunted\b"),
        (
            "Mystery & thriller",
            r"\basesin\w+|\bdetectives?\b|\binspector\w*|\bcrimen\w*|\bmurder\w*|\bthriller|\bcadaver\w*|"
            r"\bpolicia\b|\bcorpse|\bkiller|\binvestiga\w+|\bsospechos\w+|\bsuspects?\b",
        ),
        (
            "Fantasy",
            r"\bmagia\b|\bmagic\w*|\bdragon\w*|\bhechic\w+|\bbruj\w+|\bwitch\w*|\belf[oa]s?\b|\bhadas?\b|\bfae\b|"
            r"\bprofecia|\bprophecy|\breino\b|\bkingdom\b|\bwizard\w*|\bdemonios?\b",
        ),
        (
            "Romance",
            r"\bromance\b|\bromantic\w+|\benamor\w+|\bin love\b|\bhistoria de amor|\blove story|\bcompaneros? de piso|"
            r"\bcitas\b|\bdating\b|\bpareja\b|\bboda\b|\bwedding",
        ),
        (
            "Self-help",
            r"\bautoestima|\bdesarrollo personal|\bhabitos\b|\bself-help|\bmindset|\btus metas|\bmindfulness",
        ),
        (
            "Computing",
            r"\bpython\b|\bjavascript\b|\bprogramacion\b|\balgoritmos?\b|\balgorithms?\b|\bsoftware\b|\blinux\b",
        ),
        ("Cooking", r"\brecetas?\b|\brecipes?\b|\bingredientes?\b|\bingredients?\b|\bhorno\b|\bcucharad\w+"),
        (
            "Health & medicine",
            r"\banatomia|\bfisiologia|\bdiagnostico|\bpacientes?\b|\bnutricion|\bsintomas|\bpatolog\w+",
        ),
        ("Business & economics", r"\bmarketing\b|\binversion\w*|\bfinanzas|\beconomia\b|\binvestors?\b|\bstartups?\b"),
        ("Philosophy", r"\bfilosof\w+|\bmetafisic\w+|\bphilosoph\w+|\bontolog\w+|\bepistemolog\w+"),
    ]
]


def clues(text: str) -> dict[str, set[str]]:
    """The different clues a text holds, by genre."""
    text = plain(text)
    # Five letters tell «bruja» from «dragón» but not «bruja» from «brujas», which is one clue, not two.
    found = {genre: {m[0].rstrip("s")[:5] for m in rule.finditer(text)} for genre, rule in _CLUES}
    return {genre: words for genre, words in found.items() if words}


def from_text(title: str, blurb: str, body: str, inside: dict[str, set[str]] | None = None) -> str:
    """A guess from the wording, or '' unless one genre clearly stands out. `inside`: clues of some inner pages."""
    head = f"{title}. {blurb}"
    everything = plain(f"{head} {body}")
    said = Counter({g: len(rule.findall(everything)) for g, rule in _SAYS})
    top = [g for g, n in said.most_common(2) if n]
    if len(top) == 1 or (len(top) == 2 and said[top[0]] > said[top[1]]):
        return top[0]
    in_head, in_body, inside = clues(head), clues(body), inside or {}
    scores: Counter = Counter()
    for genre, _ in _CLUES:
        strong = in_head.get(genre, set())
        weak = (in_body.get(genre, set()) | inside.get(genre, set())) - strong
        # The more text we look at, the more clues appear by chance.
        if len(strong) + len(weak) >= 2 and 2 * len(strong) + len(weak) >= (4 if inside else 3):
            scores[genre] = 2 * len(strong) + len(weak)
    if not scores:
        return ""
    (genre, best), *others = scores.most_common(2)
    return genre if not others or best >= 1.4 * others[0][1] else ""
