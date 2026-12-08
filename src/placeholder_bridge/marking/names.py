"""Rule-based detection of person names from salutation, signature and letterhead context."""

import re
from collections.abc import Iterable

from placeholder_bridge.marking.patterns import Finding, resolve_overlaps

# re has no \p{Lu}: build the case classes from Latin letters up to Latin Extended-B.
_LATIN = [chr(c) for c in range(0x41, 0x250)]
_UP, _LOW = ("".join(c for c in _LATIN if test(c)) for test in (str.isupper, str.islower))
_PART = rf"[{_UP}][{_LOW}]+"
# The lookahead keeps a name from ending mid-word.
_WORD = rf"{_PART}(?:-{_PART})?(?!\w)"
# Lowercase particles may precede a name word ("van der Berg"); "der" alone may not start a name.
_PW = rf"(?:(?:von|van|de|der|den|zu|vom|zum|zur) )*{_WORD}"
_PW_FIRST = rf"(?:(?:von|van|de|zu) (?:(?:der|den|dem|la) )?)?{_WORD}"
_INITIAL = rf"[{_UP}]\."
# Single spaces only, so a name never spans a line break.
# A signature never starts with a pronoun or article ("Dein Team").
_NOT_PRONOUN = r"(?!(?:(?:Dein|Euer|Ihr|Unser)e?|Der|Die|Das)\b)"
# An initial counts as one of the 2 to 3 words.
_NAME_BODY = rf"(?:{_INITIAL} {_WORD}(?: {_WORD})?|{_WORD}(?: {_WORD}){{1,2}})"
_NAME_2_3 = rf"{_NOT_PRONOUN}(?P<name>{_NAME_BODY})"
_TITLE = r"(?:Dr|Mag|Ing|Prof)\."
_SALUTATION = r"(?:Herrn?|Frau|Familie|Hr\.|Fr\.)"
_GREETING = (
    r"(?:Mit freundlichen Grüßen|(?:Freundliche|Viele|Liebe|Beste|Herzliche) Grüße"
    r"|Danke und Grüße|Danke|MfG|Lg|LG)"
)
# All-caps letterhead name, but not a company ("MUSTERFIRMA GMBH").
_CAPS_WORD = rf"[{_UP}]{{2,}}(?!\w)"
_CAPS_NAME = rf"(?!(?:{_CAPS_WORD} )*(?:GMBH|KG|AG|OG)(?!\w)){_CAPS_WORD}(?: {_CAPS_WORD}){{1,2}}"
_LABEL = (
    r"(?:Name|Kund(?:e|in)"
    r"|(?:Antragsteller|Ansprechpartner|Sachbearbeiter|Empfänger|Absender)(?:in)?)"
)
_COMPANY = r"(?:GmbH|KG|AG|OG|mbH|e\.U\.)"

# Each regex captures the name in the group "name"; anchors and context stay unmarked.
_NAME_REGEXES = (
    re.compile(
        rf"(?<!\w)(?:{_SALUTATION} (?:{_TITLE} )*|{_TITLE} )"
        rf"(?P<name>(?:{_INITIAL} )?{_PW_FIRST}(?: {_PW}){{0,2}})"
    ),
    re.compile(rf"^{_GREETING}[!,]?[ \t]*\n(?:[ \t]*\n)*{_NAME_2_3}", re.MULTILINE),
    re.compile(
        rf"^(?:L[gG] |(?:Gruß|{_GREETING}), )(?!(?:{_SALUTATION}|{_TITLE}) ){_NAME_2_3}",
        re.MULTILINE,
    ),
    # Name line, street with house number, then postal code and city.
    re.compile(
        rf"^{_NOT_PRONOUN}(?P<name>{_NAME_BODY}|{_CAPS_NAME})[ \t]*\n"
        rf"[^\W\d_]+ \d+(?:/\d+)?[ \t]*\n\d{{4,5}} [A-ZÄÖÜ]",
        re.MULTILINE,
    ),
    # "Name: Max Muster" or "Name: Muster, Max"; a company marker in the line rules it out.
    re.compile(
        rf"^{_LABEL}: (?!.*(?<!\w){_COMPANY}(?!\w))"
        rf"(?P<name>{_WORD}, {_WORD}(?: {_WORD})?|{_WORD}(?: {_WORD}){{0,2}})(?=,|[ \t]*$)",
        re.MULTILINE,
    ),
    # E-mail header: only with "<address>" is it a display name rather than a bare address.
    re.compile(rf"^(?:Von|An|Cc|From|To): (?P<name>{_WORD}(?: {_WORD}){{0,2}}) <", re.MULTILINE),
)


def find_names(text: str, known_names: Iterable[str] = ()) -> list[Finding]:
    """Return name findings for ``text``, sorted by position, without overlaps.

    Names found by context are certain. Later occurrences of such a name are certain
    if it has several words; single words and parts of longer names are uncertain.
    Every whole-word occurrence of an entry in ``known_names`` (the user's own term
    list, blank entries ignored) is certain, so its parts count as parts of a full name.
    """
    found = [
        Finding(kind="name", start=m.start("name"), end=m.end("name"), value=m["name"])
        for regex in _NAME_REGEXES
        for m in regex.finditer(text)
    ]
    known = sorted({n.strip() for n in known_names} - {""}, key=len, reverse=True)
    if known:
        known_regex = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, known))})(?!\w)")
        found += [
            Finding(kind="name", start=m.start(), end=m.end(), value=m[0])
            for m in known_regex.finditer(text)
        ]
    found = resolve_overlaps(found)
    full = {f.value for f in found if " " in f.value}
    terms = full | {word.strip(",") for f in found for word in f.value.split()}
    if not terms:
        return found
    # One pass over the text; the longest terms come first so a full name beats its parts.
    repeats = re.compile(
        rf"(?<!\w)(?:{'|'.join(map(re.escape, sorted(terms, key=len, reverse=True)))})(?!\w)"
    )
    return sorted(
        found
        + [
            Finding(kind="name", start=m.start(), end=m.end(), value=m[0], certain=m[0] in full)
            for m in repeats.finditer(text)
            if not any(m.start() < f.end and f.start < m.end() for f in found)
        ],
        key=lambda f: f.start,
    )
