"""Rule-based detection of postal addresses (street with house number, postal code with city)."""

import re

from placeholder_bridge.marking.names import _LOW, _UP, _WORD
from placeholder_bridge.marking.patterns import Finding, resolve_overlaps

_COUNTRY = r"(?:(?:AT|DE|CH|FL|LI|A|D)-)"
# One or two city words, optionally followed by "am Main", "an der Mur", "ob der Enns".
_CITY = rf"(?:St\. )?{_WORD}(?: {_WORD})?(?: (?:am|an der|im|in|ob der|bei) {_WORD})?"
# Nothing word-like or "-" directly before, so "BA-1010" and "12-1010" are no postal codes.
# Units and states after the number ("1500 Stück", "Build 1234 Final") rule out a city.
_NOT_CITY = (
    "Euro|Franken|Dollar|Stück|Stunden|Minuten|Sekunden|Tage|Wochen|Monate|Jahre|Seiten|Punkte"
    "|Exemplare|Kilometer|Meter|Liter|Mal|Teil|Final|Beta|Erledigt"
)
_POSTAL_CITY = re.compile(
    rf"(?<![\w.,/-])(?P<country>{_COUNTRY}?)\d{{4,5}} (?!(?:{_NOT_CITY})\b){_CITY}"
)

# The words before a number that rule out a postal code ("seit 2020 Mitglied").
_NOT_POSTAL = re.compile(
    r"(?<!\S)(?:seit|bis|ab|im|vom|von|um|über|rund|ca\.|etwa|Jahre?n?|Nr\.?|Tel\.|Fax|Telefon"
    r"|Formular|Build|Version|Ticket|Artikel|Auftrag|Rechnung|Vorgang|Aktenzeichen|Code|Seite"
    r"|Gesamt|Beitrag|Lieferung|Dauer|\S*nummer) *$",
    re.IGNORECASE,
)
_FIELD_LABEL = re.compile(
    r"(?<!\w)(?:Anschrift|Adresse|Wohnort|Ort|PLZ/Ort|Lieferadresse|Rechnungsadresse): *$"
)
_NUM = r"\d{1,4}"
# A letter after a space ("12 a") only counts when no word follows directly; no trailing digit.
_HOUSE = rf"{_NUM}(?: ?[A-Za-z](?!\w))?(?:[-/]{_NUM}[A-Za-z]?)*(?:/(?:Stiege|Tür|Top) \d+)*(?!\d)"
# Context window before a match; the checks above only need the last few words.
_WINDOW = 80

_STRONG_END = r"straße|strasse|str\.|gasse|allee|zeile|ufer|kai|lände|gürtel|promenade|chaussee"
_WEAK_END = (
    "weg|platz|ring|hof|feld|berg|markt|graben|damm|steig|pfad|park|höhe|hang|winkel|tor|wall"
)
_STRONG_WORD = r"Straße|Strasse|Str\.|Gasse|Allee|Zeile|Ufer|Kai|Lände|Gürtel|Promenade"
_WEAK_WORD = "Weg|Platz|Ring|Markt|Graben|Wall|Damm|Steig|Berg|Hof"
_PREPOSITION = (
    "Am|An der|An den|Auf der|Auf dem|Im|In der|Zum|Zur|Unter den|Hinter der|Vor dem|Bei der|Beim"
)
_SUFFIXED = rf"[{_UP}][{_LOW}]+"  # followed by an ending from the lists above
# Strong endings are certain on their own; a PO box needs no street name.
_STRONG_STREET = re.compile(
    rf"(?<!\w)(?:(?:{_SUFFIXED}(?:{_STRONG_END})|{_WORD} (?:{_STRONG_WORD})"
    rf"|Straße (?:der|des) {_WORD}) {_HOUSE}|Postfach \d+(?!\d))"
)
# Before a weak word the first word is an adjective ("Hoher Markt"), not a noun ("Büro Graben").
_ADJECTIVE = rf"[{_UP}][{_LOW}]*(?:er|e|es|en|em)"
_WEAK_STREET = re.compile(
    rf"(?<!\w)(?:{_SUFFIXED}(?:{_WEAK_END})|{_ADJECTIVE} (?:{_WEAK_WORD})"
    rf"|(?:{_PREPOSITION}) {_WORD}(?: {_WORD})?|Platz (?:der|des) {_WORD}) {_HOUSE}"
)
# No ending needed ("Graben 12, 1010 Wien"), so it only counts with a postal code after it.
# One word only: longer names are covered by the forms above, and more words would swallow
# the sentence before the street ("Das Büro Graben 12").
_ANCHORED_STREET = re.compile(rf"(?<!\w){_WORD} {_HOUSE}")
# (pattern, certain on its own, report when not certain)
_STREET_FORMS = (
    (_STRONG_STREET, True, True),
    (_WEAK_STREET, False, True),
    (_ANCHORED_STREET, False, False),
)
# Between street and postal code: optional floor or entrance details, then a comma or line
# break (blank lines allowed).
_DETAIL = (
    r"(?:(?: ?/ ?|,? )(?:\d+\. (?:Stock|OG)|EG|DG)|, (?:Hinterhaus|Hof|(?:Tür|Stiege|Top) \d+))"
)
_LINK = re.compile(rf"{_DETAIL}{{0,2}}(?:, |\r?\n(?:[ \t]*\r?\n)*)")
# The recipient after "c/o": one to four capitalized words (company suffixes like "KG" count).
_CARE_OF = re.compile(rf"(?<!\w)c/o ([{_UP}]\w*(?: [{_UP}]\w*){{0,3}})")
_NOT_STREET = frozenset(
    "Parkplatz Stellplatz Arbeitsplatz Sitzplatz Spielplatz Bahnsteig Innenhof Bauhof Eingabefeld"
    " Textfeld Rechtsweg Dienstweg Fluchtweg Seite Zimmer Raum Kapitel Abschnitt Punkt Pos. Nr."
    " Tür Stiege Top Jahr Woche Tag Monat Version Gleis Termin Montag Dienstag Mittwoch"
    " Donnerstag Freitag"
    " Samstag Sonntag Januar Jänner Februar März April Mai Juni Juli August September Oktober"
    " November Dezember".split()
)


def _link_end(text: str, pos: int) -> int:
    """Return where the separator after ``pos`` ends, or -1 if there is none."""
    m = _LINK.match(text, pos)
    return m.end() if m else -1


def _find_streets(text: str, postal_starts: set[int]) -> list[Finding]:
    found = []
    for regex, always, keep in _STREET_FORMS:
        for m in regex.finditer(text):
            if any(word in _NOT_STREET for word in m[0].split()):
                continue
            before = text[max(0, m.start() - _WINDOW) : m.start()]
            certain = (
                always
                or _link_end(text, m.end()) in postal_starts
                or bool(_FIELD_LABEL.search(before))
            )
            if certain or keep:
                found.append(
                    Finding(
                        kind="street", start=m.start(), end=m.end(), value=m[0], certain=certain
                    )
                )
    # Stable sort: for an identical span the certain finding wins in resolve_overlaps.
    return sorted(found, key=lambda f: not f.certain)


def _street_repeats(text: str, streets: list[Finding]) -> list[Finding]:
    """Return uncertain findings for later mentions of a certain street's name."""
    names = {
        re.sub(rf" {_HOUSE}$", "", s.value)
        for s in streets
        if s.certain and not s.value.startswith("Postfach")
    }
    if not names:
        return []
    # One pass over the text; the longest names come first.
    regex = re.compile(
        rf"(?<!\w)(?:{'|'.join(map(re.escape, sorted(names, key=len, reverse=True)))})(?!\w)"
    )
    return [
        Finding(kind="street", start=m.start(), end=m.end(), value=m[0], certain=False)
        for m in regex.finditer(text)
    ]


def _postal_matches(text: str) -> list[tuple[re.Match[str], bool]]:
    """Return postal code matches, each flagged certain by country prefix or field label."""
    found = []
    for m in _POSTAL_CITY.finditer(text):
        before = text[max(0, m.start() - _WINDOW) : m.start()]
        if not _NOT_POSTAL.search(before):
            found.append((m, bool(m["country"] or _FIELD_LABEL.search(before))))
    return found


def find_addresses(text: str) -> list[Finding]:
    """Return address findings for ``text``, sorted by position, without overlaps.

    A street is certain with a strong ending ("-straße", "-gasse"), a postal code after it
    or a field label before it; otherwise a weak ending ("-weg", "-platz") is uncertain.
    A postal code with city is certain with a country prefix, a street before it or a
    field label ("Anschrift:"); otherwise it is uncertain.
    Later mentions of a certain street's name without house number and the recipient after
    "c/o" are reported as uncertain.
    """
    postals = _postal_matches(text)
    streets = _find_streets(text, {m.start() for m, _ in postals})
    after_street = {_link_end(text, street.end) for street in streets}
    postal_cities = [
        Finding(
            kind="postal_city",
            start=m.start(),
            end=m.end(),
            value=m[0],
            certain=anchored or m.start() in after_street,
        )
        for m, anchored in postals
    ]
    care_of = [
        Finding(kind="address", start=m.start(1), end=m.end(1), value=m[1], certain=False)
        for m in _CARE_OF.finditer(text)
    ]
    return resolve_overlaps(postal_cities + streets + care_of + _street_repeats(text, streets))
