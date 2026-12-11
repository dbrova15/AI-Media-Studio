"""Підготовка окремої копії українського сценарію для синтезу."""

import re
import unicodedata


ACUTE = "\u0301"
APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "ʻ": "'", "\u00a0": " "})
DICTIONARY_GROUPS = ("exceptions", "proper_names", "world_terms")
BOUNDARY = re.compile(r'(?<=[.!?…»”"])\s+(?=\S)')
ABBREVIATION = re.compile(r'(?<!\w)(?:ім|вул|проф|див|напр|стор|обл|тис|млн|м|р)\.$', re.I)


def strip_stress(text):
    return unicodedata.normalize("NFC", text).replace(ACUTE, "")


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).translate(APOSTROPHES).split())


def sentence_spans(text):
    start = 0
    for boundary in BOUNDARY.finditer(text):
        sentence = text[start:boundary.start()]
        if sentence.rstrip('»”"').endswith((".", "!", "?", "…")) and not ABBREVIATION.search(sentence):
            yield sentence.strip()
            start = boundary.end()
    if text[start:].strip():
        yield text[start:].strip()


def pronunciation_entries(dictionary):
    if not isinstance(dictionary, dict) or dictionary.keys() - set(DICTIONARY_GROUPS):
        raise ValueError("Словник приймає exceptions, proper_names і world_terms")
    entries = {}
    for group in DICTIONARY_GROUPS:
        values = dictionary.get(group, {})
        if not isinstance(values, dict):
            raise ValueError(f"{group}: очікується об’єкт зі словами та вимовою")
        for word, reading in values.items():
            if not isinstance(word, str) or not isinstance(reading, str) or not normalize(word) or not normalize(reading):
                raise ValueError(f"{group}: ключ і вимова мають бути непорожніми рядками")
            key = strip_stress(normalize(word)).casefold()
            if not key:
                raise ValueError(f"{group}: ключ має містити текст поза знаком наголосу")
            entries[key] = normalize(reading)
    return entries


def with_dictionary(text, entries):
    if not entries:
        return text
    variants = "|".join(re.escape(key) for key in sorted(entries, key=len, reverse=True))
    boundaries = r"\w'\u0301-"
    pattern = rf"(?<![{boundaries}])(?:{variants})(?![{boundaries}])"

    def replace(match):
        source = match[0]
        reading = entries[source.casefold()]
        return reading[:1].upper() + reading[1:] if source[0].isupper() else reading

    # Підготований наголос блокує заміну. Для слів після нього збіг знову можливий.
    return re.sub(pattern, replace, text, flags=re.IGNORECASE)


def pauses_for(settings, count):
    if not isinstance(settings, dict) or settings.keys() - {"sentence_ms", "after_ms"}:
        raise ValueError("pauses приймає sentence_ms та after_ms")
    default = settings.get("sentence_ms", 400)
    overrides = settings.get("after_ms", {})
    if not isinstance(overrides, dict) or overrides.keys() - {str(i + 1) for i in range(count)}:
        raise ValueError("after_ms використовує номери речень від 1")
    for pause in [default, *overrides.values()]:
        if type(pause) is not int or not 0 <= pause <= 60000:
            raise ValueError("Пауза має бути цілим числом від 0 до 60000 мс")
    return [overrides.get(str(i + 1), default if i + 1 < count else 0) for i in range(count)]


def prepare(text, dictionary, pauses):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Потрібен непорожній рядок text")
    originals = list(sentence_spans(text))
    entries = pronunciation_entries(dictionary)
    gaps = pauses_for(pauses, len(originals))
    return [{"text": original, "prepared_text": with_dictionary(normalize(original), entries), "pause_ms": gap}
            for original, gap in zip(originals, gaps, strict=True)]
