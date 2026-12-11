"""Англомовна підготовка без зміни сценарію й субтитрів."""

import re


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred"))
ABBREVIATIONS = {"Mr.": "Mister", "Mrs.": "Missus", "Ms.": "Miz", "Dr.": "Doctor", "Prof.": "Professor",
                 "e.g.": "for example", "i.e.": "that is", "etc.": "and so on", "vs.": "versus"}
NUMBER = re.compile(r"(?<!\w)-?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+|st|nd|rd|th)?(?!\w)", re.I)
END_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[\"“‘(]*[A-Z0-9])")


def cardinal(num):
    if num < 20:
        return ONES[num]
    if num < 100:
        high, low = divmod(num, 10)
        return TENS[high] + ("-" + ONES[low] if low else "")
    for value, label in SCALES:
        if num >= value:
            high, low = divmod(num, value)
            return f"{cardinal(high)} {label}" + (f" {cardinal(low)}" if low else "")


def number_words(match):
    token = match[0].replace(",", "").lower()
    sign = "minus " if token.startswith("-") else ""
    value = token.lstrip("-")
    if len(value) > 15:
        return sign + " ".join(ONES[int(ch)] for ch in value if ch.isdigit())
    if "." in value:
        integer, fraction = value.split(".", 1)
        return sign + cardinal(int(integer)) + " point " + " ".join(ONES[int(c)] for c in fraction)
    if value.endswith(("st", "nd", "rd", "th")):
        phrase = cardinal(int(value[:-2]))
        pieces = re.split(r"([ -])", phrase)
        special = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
                   "nine": "ninth", "twelve": "twelfth"}
        last = pieces[-1]
        pieces[-1] = special.get(last, last[:-1] + "ieth" if last.endswith("y") else last + "th")
        return sign + "".join(pieces)
    if len(value) > 1 and value.startswith("0"):
        return sign + " ".join(ONES[int(c)] for c in value)
    return sign + cardinal(int(value))


def replace_terms(text, entries):
    if not entries:
        return text
    lookup = {key.casefold(): value for key, value in entries.items()}
    keys = "|".join(re.escape(key) for key in sorted(lookup, key=len, reverse=True))
    return re.sub(rf"(?<!\w)(?:{keys})(?!\w)", lambda match: lookup[match[0].casefold()], text, flags=re.I)


def sentences(paragraph):
    start = 0
    for boundary in END_SENTENCE.finditer(paragraph):
        part = paragraph[start:boundary.start()]
        last = part.rsplit(maxsplit=1)[-1]
        if last in ABBREVIATIONS or re.fullmatch(r"(?:[A-Z]\.)+", last):
            continue
        yield part
        start = boundary.end()
    yield paragraph[start:]


def chunks(text, limit):
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        current = ""
        for sentence in sentences(" ".join(paragraph.split())):
            if not sentence:
                continue
            if len(sentence) > limit:
                if current:
                    yield current
                    current = ""
                while len(sentence) > limit:
                    end = sentence.rfind(" ", 0, limit + 1)
                    if end <= 0:
                        raise ValueError("Задовге слово для межі фрагмента")
                    yield sentence[:end]
                    sentence = sentence[end + 1:]
            if current and len(current) + len(sentence) + 1 > limit:
                yield current
                current = ""
            current = f"{current} {sentence}".strip()
        if current:
            yield current


def prepare(text, language, dictionary, pause_ms, limit, *, verbatim=False):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Потрібен непорожній текст")
    if not isinstance(dictionary, dict) or any(not isinstance(k, str) or not k.strip() or
                                                not isinstance(v, str) or not v.strip() for k, v in dictionary.items()):
        raise ValueError("Словник вимови має містити непорожні текстові пари")
    result = []
    parts = [text.strip()] if verbatim else list(chunks(text, limit))
    for original in parts:
        options = original if verbatim else replace_terms(original, dictionary)
        if language == "English" and not verbatim:
            options = NUMBER.sub(number_words, replace_terms(options, ABBREVIATIONS))
            options = re.sub(r"\b[A-Z]{2,5}\b", lambda m: ".".join(m[0]) + ".", options)
        result.append({"text": original, "prepared_text": options, "pause_ms": pause_ms})
    result[-1]["pause_ms"] = 0
    return result
