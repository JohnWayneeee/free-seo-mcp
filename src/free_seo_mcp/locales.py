"""Per-language expansion data: alphabets and question prefixes."""

QUESTION_PREFIXES: dict[str, list[str]] = {
    "ru": ["как", "почему", "что такое", "зачем", "где", "когда", "сколько стоит", "какой лучше"],
    "en": ["how to", "why", "what is", "where", "when", "how much", "best", "vs"],
    "es": ["como", "por que", "que es", "donde", "cuando", "cuanto cuesta", "mejor"],
    "pt": ["como", "por que", "o que e", "onde", "quando", "quanto custa", "melhor"],
    "de": ["wie", "warum", "was ist", "wo", "wann", "wie viel kostet", "beste"],
    "fr": ["comment", "pourquoi", "qu'est-ce que", "où", "quand", "combien coûte", "meilleur"],
    "it": ["come", "perché", "cos'è", "dove", "quando", "quanto costa", "migliore"],
}

_LATIN = list("abcdefghijklmnopqrstuvwxyz")
ALPHABETS: dict[str, list[str]] = {
    "ru": list("абвгдежзиклмнопрстуфхцчшщэюя"),
    "en": _LATIN,
    "es": _LATIN + ["ñ"],
    "pt": _LATIN,
    "de": _LATIN,
    "fr": _LATIN,
    "it": _LATIN,
}


def alphabet(hl: str) -> list[str]:
    return ALPHABETS.get(hl.split("-")[0], _LATIN)


def question_prefixes(hl: str) -> list[str]:
    return QUESTION_PREFIXES.get(hl.split("-")[0], QUESTION_PREFIXES["en"])


# Bottom-of-funnel autocomplete probes. `{seed}` is replaced with the brand or product.
BOFU_PATTERNS: dict[str, list[str]] = {
    "en": [
        "{seed} vs",
        "{seed} alternative",
        "{seed} alternatives",
        "best {seed} for",
        "{seed} pricing",
        "{seed} review",
        "{seed} reviews",
        "{seed} for",
    ],
    "ru": [
        "{seed} или",
        "{seed} vs",
        "{seed} альтернатива",
        "{seed} аналоги",
        "лучший {seed} для",
        "{seed} цена",
        "{seed} отзыв",
        "{seed} отзывы",
        "{seed} для",
    ],
    "es": [
        "{seed} vs",
        "{seed} alternativa",
        "{seed} alternativas",
        "mejor {seed} para",
        "{seed} precio",
        "{seed} opinion",
        "{seed} opiniones",
        "{seed} para",
    ],
    "pt": [
        "{seed} vs",
        "{seed} alternativa",
        "{seed} alternativas",
        "melhor {seed} para",
        "{seed} preco",
        "{seed} review",
        "{seed} opinioes",
        "{seed} para",
    ],
    "de": [
        "{seed} vs",
        "{seed} alternative",
        "{seed} alternativen",
        "beste {seed} fur",
        "{seed} preis",
        "{seed} test",
        "{seed} erfahrungen",
        "{seed} fur",
    ],
    "fr": [
        "{seed} vs",
        "{seed} alternative",
        "{seed} alternatives",
        "meilleur {seed} pour",
        "{seed} prix",
        "{seed} avis",
        "{seed} test",
        "{seed} pour",
    ],
    "it": [
        "{seed} vs",
        "{seed} alternativa",
        "{seed} alternative",
        "migliore {seed} per",
        "{seed} prezzo",
        "{seed} recensione",
        "{seed} recensioni",
        "{seed} per",
    ],
}


def bofu_queries(seed: str, hl: str) -> list[str]:
    patterns = BOFU_PATTERNS.get(hl.split("-")[0], BOFU_PATTERNS["en"])
    return [pattern.format(seed=seed) for pattern in patterns]


def parse_locale(locale: str) -> tuple[str, str]:
    """'es:mx' -> ('es', 'mx'); 'en' -> ('en', 'en')."""
    hl, _, gl = locale.partition(":")
    return hl, gl or hl
