import pytest

from placeholder_bridge.marking.addresses import find_addresses


def _postal(text: str) -> list[tuple[str, bool]]:
    return [(f.value, f.certain) for f in find_addresses(text) if f.kind == "postal_city"]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Musterweg 12, 1010 Wien", "1010 Wien"),
        ("Musterweg 12\n1010 Wien\n", "1010 Wien"),
        ("Max Mustermann\nBeispielgasse 3/7\n8010 Graz\n\nGraz, am 17.09.2026", "8010 Graz"),
        ("Graben 12, 1010 Wien", "1010 Wien"),
        ("Postfach 1234, 1010 Wien", "1010 Wien"),
        ("Neue Anschrift: Musterallee 14-16, 80331 München", "80331 München"),
        ("Hauptstraße 1, 2700 Wiener Neustadt", "2700 Wiener Neustadt"),
        ("Musterweg 3, 60311 Frankfurt am Main", "60311 Frankfurt am Main"),
        ("Hauptplatz 2, 8600 Bruck an der Mur", "8600 Bruck an der Mur"),
        ("Musterdorf 45\n4866 Musterdorf am See", "4866 Musterdorf am See"),
        ("Anschrift: Lindenweg 7, 3100 St. Pölten", "3100 St. Pölten"),
        ("Musterweg 1, 1210 Wien-Floridsdorf", "1210 Wien-Floridsdorf"),
        ("Lieferadresse: Beispielstraße 5a, A-1010 Wien", "A-1010 Wien"),
        ("Musterweg 5, D-80331 München", "D-80331 München"),
        ("Bahnhofstrasse 10, CH-8001 Zürich", "CH-8001 Zürich"),
        ("Bitte an A-1010 Wien senden.", "A-1010 Wien"),
        ("Anschrift: 1010 Wien", "1010 Wien"),
        ("Wohnort: 6020 Innsbruck", "6020 Innsbruck"),
        ("Musterfirma GmbH, Hauptplatz 1, 4020 Linz", "4020 Linz"),
        ("Unter den Linden 1, 10117 Berlin", "10117 Berlin"),
    ],
)
def test_find_addresses_reports_postal_code_and_city_as_certain(text: str, value: str) -> None:
    assert _postal(text) == [(value, True)]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Wir liefern nach 1010 Wien.", "1010 Wien"),
        ("Die Filiale in 8010 Graz hat geschlossen.", "8010 Graz"),
    ],
)
def test_find_addresses_reports_postal_code_without_anchor_as_uncertain(
    text: str, value: str
) -> None:
    assert _postal(text) == [(value, False)]


@pytest.mark.parametrize(
    "text",
    [
        "Betrag 1234 EUR",
        "Im Jahr 2026 Kunde geworden, seit 2020 Mitglied.",
        "Kundennummer 30418 Bitte angeben",
        "Rechnung Nr. 12345 Muster",
        "Auftrag 123456 Wien",
        "Wien, 4. Oktober 2026",
        "1010 wien",
        "Tel. +43 1 5550 1234, Fax 4000 Linz",
        "Formular BA-1010 Wien",
        "Teil 12-1010 Wien",
    ],
)
def test_find_addresses_ignores_numbers_that_are_no_postal_code(text: str) -> None:
    assert _postal(text) == []


def _streets(text: str) -> list[tuple[str, bool]]:
    return [(f.value, f.certain) for f in find_addresses(text) if f.kind == "street"]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        # Strong suffix: certain on its own.
        ("Treffpunkt ist die Musterstraße 4.", "Musterstraße 4"),
        ("Bahnhofstrasse 10", "Bahnhofstrasse 10"),
        ("Musterstr. 7, 50667 Köln", "Musterstr. 7"),
        ("Beispielgasse 3/7", "Beispielgasse 3/7"),
        ("Musterallee 14-16", "Musterallee 14-16"),
        ("Wohnhaft in der Musterzeile 3/2/7, 1100 Wien.", "Musterzeile 3/2/7"),
        ("Beispielgasse 8/Top 5\n8020 Graz", "Beispielgasse 8/Top 5"),
        ("Beispielgasse 4/Stiege 2/Tür 7, 1030 Wien", "Beispielgasse 4/Stiege 2/Tür 7"),
        ("Lieferadresse: Beispielstraße 5a, A-1010 Wien", "Beispielstraße 5a"),
        ("Musterstraße 12 a, 50667 Köln", "Musterstraße 12 a"),
        ("Kärntner Straße 5", "Kärntner Straße 5"),
        ("Lerchenfelder Gürtel 43", "Lerchenfelder Gürtel 43"),
        # Weak suffix, preposition or no suffix: certain with postal code or label.
        ("Musterweg 12, 1010 Wien", "Musterweg 12"),
        ("Max Mustermann\nMusterweg 12\n1010 Wien", "Musterweg 12"),
        ("Musterfirma GmbH, Hauptplatz 1, 4020 Linz", "Hauptplatz 1"),
        ("Hoher Markt 8, 1010 Wien", "Hoher Markt 8"),
        ("Graben 12, 1010 Wien", "Graben 12"),
        ("Musterdorf 45\n4866 Musterdorf am See", "Musterdorf 45"),
        ("Am Hang 5, 6020 Innsbruck", "Am Hang 5"),
        ("Unter den Linden 1, 10117 Berlin", "Unter den Linden 1"),
        ("Platz der Republik 1, 11011 Berlin", "Platz der Republik 1"),
        ("Anschrift: Lindenweg 7", "Lindenweg 7"),
        ("Postfach 1234", "Postfach 1234"),
        ("Senden Sie das an Musterstraße 3, 1010 Wien.", "Musterstraße 3"),
        ("Das Büro Graben 12, 1010 Wien", "Graben 12"),
        ("Bitte An der Au 3, 1010 Wien", "An der Au 3"),
    ],
)
def test_find_addresses_reports_street_as_certain(text: str, value: str) -> None:
    assert _streets(text) == [(value, True)]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Treffpunkt am Hauptplatz 3.", "Hauptplatz 3"),
        ("Am Hang 5 treffen wir uns.", "Am Hang 5"),
        ("Das Fest ist am Hoher Markt 8.", "Hoher Markt 8"),
    ],
)
def test_find_addresses_reports_weak_street_without_anchor_as_uncertain(
    text: str, value: str
) -> None:
    assert _streets(text) == [(value, False)]


@pytest.mark.parametrize(
    "text",
    [
        "Parkplatz 3 und Bahnsteig 4 sind frei, Innenhof 2 gesperrt.",
        "Siehe Seite 12, Zimmer 12 und Pos. 1.",
        "Im Jahr 2026 und am Montag 3 Termine",
        "Kapitel 3, Abschnitt 4, Punkt 2",
        "Arbeitsplatz 2 und Stellplatz 7",
        "Eingabefeld 3",
        "Betrag 1234 EUR",
        "Wien, 4. Oktober 2026",
    ],
)
def test_find_addresses_ignores_street_lookalikes(text: str) -> None:
    assert _streets(text) == []


def test_find_addresses_reports_street_and_postal_city_in_order() -> None:
    text = "Musterweg 12, 1010 Wien"

    assert [(f.kind, f.value) for f in find_addresses(text)] == [
        ("street", "Musterweg 12"),
        ("postal_city", "1010 Wien"),
    ]


def _all(text: str) -> list[tuple[str, str, bool]]:
    return [(f.kind, f.value, f.certain) for f in find_addresses(text)]


@pytest.mark.parametrize(
    ("text", "street", "postal"),
    [
        # 1: any recognised street makes the postal code certain, also abbreviated ones.
        ("Beispielstr. 9, 1050 Wien", "Beispielstr. 9", "1050 Wien"),
        ("Linzer Str. 12\n4020 Linz", "Linzer Str. 12", "4020 Linz"),
        # 2: blank lines between street and postal code.
        ("Musterweg 3\n\n6020 Innsbruck", "Musterweg 3", "6020 Innsbruck"),
        ("Musterweg 3\n  \n6020 Innsbruck", "Musterweg 3", "6020 Innsbruck"),
        # 3: floor and location details between house number and postal code.
        ("Hauptstr. 5 / 3. Stock, 1010 Wien", "Hauptstr. 5", "1010 Wien"),
        ("Musterweg 7, 2. OG, 1010 Wien", "Musterweg 7", "1010 Wien"),
        ("Musterweg 7 EG, 1010 Wien", "Musterweg 7", "1010 Wien"),
        ("Musterweg 7, Hinterhaus, 1010 Wien", "Musterweg 7", "1010 Wien"),
        ("Musterweg 7, Tür 4, 1010 Wien", "Musterweg 7", "1010 Wien"),
    ],
)
def test_find_addresses_links_street_and_postal_code(text: str, street: str, postal: str) -> None:
    assert _all(text) == [("street", street, True), ("postal_city", postal, True)]


@pytest.mark.parametrize(
    "text",
    [
        # 4: amounts and identifiers that look like a postal code with city.
        "Beitrag 2023 Euro",
        "Lieferung 1500 Stück",
        "Gesamt 1200 Franken, Dauer 1440 Minuten",
        "Formular 4321 Teil B",
        "Build 1234 Final",
        "Version 2024 Beta",
        "Ticket 5678 Erledigt",
    ],
)
def test_find_addresses_ignores_amounts_and_identifiers(text: str) -> None:
    assert find_addresses(text) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Wohnhaft in der Musterzeile 3/2/7. Die Musterzeile ist ruhig.",
            [("street", "Musterzeile 3/2/7", True), ("street", "Musterzeile", False)],
        ),
        (
            "Kärntner Straße 5, 1010 Wien. In der Kärntner Straße ist viel los.",
            [
                ("street", "Kärntner Straße 5", True),
                ("postal_city", "1010 Wien", True),
                ("street", "Kärntner Straße", False),
            ],
        ),
        # Uncertain streets and PO boxes are not repeated.
        (
            "Treffpunkt am Hauptplatz 3. Der Hauptplatz ist groß.",
            [("street", "Hauptplatz 3", False)],
        ),
        ("Postfach 1234. Das Postfach ist leer.", [("street", "Postfach 1234", True)]),
    ],
)
def test_find_addresses_repeats_certain_street_name_as_uncertain(
    text: str, expected: list[tuple[str, str, bool]]
) -> None:
    assert _all(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "c/o Beispiel KG\nMusterweg 1\n1010 Wien",
            [
                ("address", "Beispiel KG", False),
                ("street", "Musterweg 1", True),
                ("postal_city", "1010 Wien", True),
            ],
        ),
        (
            "c/o Musterfirma\nMusterweg 1\n1010 Wien",
            [
                ("address", "Musterfirma", False),
                ("street", "Musterweg 1", True),
                ("postal_city", "1010 Wien", True),
            ],
        ),
        ("Bitte c/o Musterfirma GmbH zustellen.", [("address", "Musterfirma GmbH", False)]),
        ("Brief c/o Müller, danke", [("address", "Müller", False)]),
        ("Gruß c/o", []),
    ],
)
def test_find_addresses_marks_care_of_recipient_as_uncertain(
    text: str, expected: list[tuple[str, str, bool]]
) -> None:
    assert _all(text) == expected


def test_find_addresses_reports_kind_and_position() -> None:
    text = "Musterweg 12, 1010 Wien"

    [finding] = [f for f in find_addresses(text) if f.kind == "postal_city"]

    assert (finding.start, finding.end) == (14, 23)
    assert text[finding.start : finding.end] == finding.value
