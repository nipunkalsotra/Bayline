"""Text normalisation shared by every rule: raw text is never mutated in place."""

import itertools
import re
import unicodedata

from agent.contracts import Message

REG_RE = re.compile(r"\b([A-Z]{2})[\s\-]?(\d{1,2})[\s\-]?([A-Z]{1,3})[\s\-]?(\d{1,4})\b", re.IGNORECASE)
MAX_SPOKEN_VARIANTS = 16
CLAUSE_SPLIT_RE = re.compile(
    r"[.!?;,\n]|\bbut\b|\blekin\b|\baur\b|\bwaise\b|\bbas\b|\btoh\b|\bisliye\b"
    r"|\bऔर\b|\bतो\b|\bइसलिए\b|।"
)

# Spoken registrations: Devanagari and Roman letter names plus digit words.
# fmt: off
_LETTER_WORDS_RAW: dict[str, str] = {
    # A few spoken letter names are genuinely ambiguous, so every reading stays a candidate.
    "a": "A", "ay": "A", "bee": "B", "see": "C", "cee": "C", "dee": "D", "ee": "E",
    "ef": "F", "eff": "F", "jee": "GJ", "gee": "G", "aitch": "H", "haitch": "H", "eye": "I",
    "jay": "J", "kay": "K", "ke": "K", "el": "L", "ell": "L", "em": "M", "en": "N", "oh": "O0",
    "pee": "P", "cue": "Q", "queue": "Q", "aar": "R", "ar": "R", "ess": "S", "es": "S",
    "tee": "T", "yu": "U", "vee": "V", "ex": "X", "wai": "Y", "why": "Y", "zed": "Z", "zee": "Z",
    "के": "K", "ए": "A", "बी": "B", "सी": "C", "डी": "D", "ई": "E", "एफ": "F", "जी": "G",
    "एच": "H", "आई": "I", "जे": "J", "एल": "L", "एम": "M", "एन": "N", "ओ": "O", "पी": "P",
    "क्यू": "Q", "आर": "R", "एस": "S", "टी": "T", "यू": "U", "वी": "V", "डब्ल्यू": "W",
    "एक्स": "X", "वाई": "Y", "ज़ेड": "Z", "जेड": "Z",
}
_DIGIT_WORDS_RAW = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9,
    "ज़ीरो": 0, "जीरो": 0, "वन": 1, "टू": 2, "थ्री": 3, "फोर": 4, "फ़ोर": 4, "फाइव": 5,
    "सिक्स": 6, "सेवन": 7, "एट": 8, "नाइन": 9,
}
# fmt: on
_HINDI_NUMBERS = """एक1 दो2 तीन3 चार4 पांच5 पाँच5 छह6 छः6 सात7 आठ8 नौ9 दस10 ग्यारह11 बारह12 तेरह13
चौदह14 पंद्रह15 पन्द्रह15 सोलह16 सत्रह17 अठारह18 उन्नीस19 बीस20 इक्कीस21 बाईस22 तेईस23 चौबीस24
पच्चीस25 छब्बीस26 सत्ताईस27 अट्ठाईस28 अठाईस28 उनतीस29 तीस30 इकतीस31 बत्तीस32 तैंतीस33 चौंतीस34
पैंतीस35 छत्तीस36 सैंतीस37 अड़तीस38 उनतालीस39 चालीस40 इकतालीस41 बयालीस42 तैंतालीस43 चवालीस44
पैंतालीस45 छियालीस46 सैंतालीस47 अड़तालीस48 उनचास49 पचास50 इक्यावन51 बावन52 तिरेपन53 चौवन54
पचपन55 छप्पन56 सत्तावन57 अट्ठावन58 उनसठ59 साठ60 इकसठ61 बासठ62 तिरेसठ63 चौंसठ64 पैंसठ65
छियासठ66 सड़सठ67 अड़सठ68 उनहत्तर69 सत्तर70 इकहत्तर71 बहत्तर72 तिहत्तर73 चौहत्तर74 पचहत्तर75
छिहत्तर76 सतहत्तर77 अठहत्तर78 उनासी79 अस्सी80 इक्यासी81 बयासी82 तिरासी83 चौरासी84 पचासी85
छियासी86 सत्तासी87 अठासी88 नवासी89 नब्बे90 इक्यानबे91 बानबे92 तिरानबे93 चौरानबे94 पंचानबे95
छियानबे96 सत्तानबे97 अट्ठानबे98 निन्यानबे99"""
_LETTER_WORDS = {k.replace("\u093c", ""): v for k, v in _LETTER_WORDS_RAW.items()}
_NUMBER_WORDS: dict[str, str] = {w.replace("\u093c", ""): str(n) for w, n in _DIGIT_WORDS_RAW.items()}
for _tok in _HINDI_NUMBERS.split():
    _word, _num = re.match(r"(\D+)(\d+)", _tok).groups()
    _NUMBER_WORDS[_word.replace("\u093c", "")] = _num


def nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def denukta(text: str) -> str:
    """Devanagari nukta never composes under NFKC, so fold both spellings together."""
    return text.replace("\u093c", "")


def norm_text(text: str) -> str:
    """Lowercased, whitespace-collapsed analysis view."""
    return re.sub(r"\s+", " ", nfkc(text).lower()).strip()


def norm_reg(value: str | None) -> str | None:
    return None if value is None else re.sub(r"[\s\-]", "", nfkc(str(value))).upper()


def norm_phone(value: str) -> str:
    digits = re.sub(r"[\s\-()]", "", nfkc(value))
    return digits if digits.startswith("+") else "+" + digits


def caps_ratio(text: str) -> float:
    letters = [c for c in text if c.isalpha() and c.isascii()]
    if len(letters) < 12:
        return 0.0
    return sum(c.isupper() for c in letters) / len(letters)


def written_regs(text: str) -> list[str]:
    """Registration numbers written in digits, e.g. 'KA05 MH 1234'."""
    return [norm_reg("".join(m.groups())) for m in REG_RE.finditer(nfkc(text))]


def spoken_regs(text: str) -> list[str]:
    """Registrations dictated in a voice note; verify these against lookup before use."""
    tokens = re.findall(r"[\u0900-\u097f]+|[^\W\d_]+|\d+", denukta(nfkc(text).lower()))
    found: list[str] = []
    run: list[tuple[str, ...]] = []
    for token in [*tokens, None]:
        options = None if token is None else _spoken_options(token)
        if options is None:
            found += _regs_from_run(run)
            run = []
        else:
            run.append(options)
    return list(dict.fromkeys(found))


def _spoken_options(token: str) -> tuple[str, ...] | None:
    """Every reading this spoken token could stand for, or None if it is an ordinary word."""
    if token.isdigit():
        return (token,) if len(token) <= 4 else None
    letter = _LETTER_WORDS.get(token)
    if letter is not None:
        return tuple(letter)  # ambiguous names such as "jee" carry more than one reading
    number = _NUMBER_WORDS.get(token)
    return (number,) if number is not None else None


def _regs_from_run(run: list[tuple[str, ...]]) -> list[str]:
    if not run:
        return []
    variants = 1
    for options in run:
        variants *= len(options)
    if variants > MAX_SPOKEN_VARIANTS:
        run = [(options[0],) for options in run]
    results: list[str] = []
    for combo in itertools.product(*run):
        joined = "".join(combo)
        results += [norm_reg("".join(m.groups())) for m in REG_RE.finditer(joined)]
    return results


def mask_regs(text: str) -> str:
    """Blank out registration digits so date rules never read them as dates."""
    return REG_RE.sub(lambda m: " " * len(m.group(0)), nfkc(text))


def clauses(text: str) -> list[str]:
    return [c.strip() for c in CLAUSE_SPLIT_RE.split(text) if c.strip()]


def customer_messages(messages: list[Message]) -> list[Message]:
    """Chronological customer turns, excluding forwarded content, which carries no authority."""
    return [m for m in ordered(messages) if m.sender == "customer" and m.type != "forwarded"]


def ordered(messages: list[Message]) -> list[Message]:
    """Stable chronological order: timestamp first, original position as tie-break."""
    return [m for _, m in sorted(enumerate(messages), key=lambda pair: (pair[1].ts, pair[0]))]
