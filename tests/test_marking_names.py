import pytest

from placeholder_bridge.marking.names import find_names


def _certain(text: str) -> list[str]:
    return [f.value for f in find_names(text) if f.certain]


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Herr Klein hat heute angerufen.", ["Klein"]),
        ("Sehr geehrte Frau Sommer, danke.", ["Sommer"]),
        ("Termin mit Dr. Anna Muster am Montag.", ["Anna Muster"]),
        ("Herr Mag. Max Mustermann", ["Max Mustermann"]),
        ("Frau Anna-Lena Muster-Beispiel ist neu", ["Anna-Lena Muster-Beispiel"]),
        ("Frau Erika Musterfrau, Musterweg 12, 1010 Wien", ["Erika Musterfrau"]),
        ("Hallo Frau Muster,\n\nAnbei die Unterlagen", ["Muster"]),
        ("Bitte an Herrn Max Mustermann weiterleiten.", ["Max Mustermann"]),
        ("Hr. Mustermann und Fr. Musterfrau kommen.", ["Mustermann", "Musterfrau"]),
        ("z. Hd. Frau Anna Maria Muster", ["Anna Maria Muster"]),
        ("Frau Zoë Lefèvre hat geschrieben.", ["Zoë Lefèvre"]),
        ("Herr Łukasz Wiśniewski ruft an.", ["Łukasz Wiśniewski"]),
        ("Mit freundlichen Grüßen\nRenée Müller-Lüdenscheidt", ["Renée Müller-Lüdenscheidt"]),
    ],
)
def test_find_names_after_salutation_or_title(text: str, names: list[str]) -> None:
    assert _certain(text) == names


@pytest.mark.parametrize(
    "text",
    [
        "Sehr geehrte Damen und Herren,",
        "Fragen an die Frauenberatung",
        "Im Mai bleibt es klein und fein, der Winter kommt später.",
        "Musterfirma GmbH, Hauptplatz 1, 4020 Linz",
        "Liebe Grüße\nDein Team",
        "Viele Grüße\nIhr Kundendienst",
        "Die Herrnhuter Sterne leuchten.",
    ],
)
def test_find_names_ignores_text_without_name_context(text: str) -> None:
    assert find_names(text) == []


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Mit freundlichen Grüßen\nErika Musterfrau", ["Erika Musterfrau"]),
        ("Viele Grüße\nAnna Muster\n", ["Anna Muster"]),
        ("Danke!\nLena Beispiel", ["Lena Beispiel"]),
        ("Danke und Grüße\nJonas Beispiel, Kundennummer KD-48213", ["Jonas Beispiel"]),
        ("Freundliche Grüße\n\nMax Mustermann\nTel. +43 316 555 12 34", ["Max Mustermann"]),
        ("Lg Jürgen Größl", ["Jürgen Größl"]),
    ],
)
def test_find_names_in_signature_after_greeting(text: str, names: list[str]) -> None:
    assert _certain(text) == names


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Name: Erika Musterfrau", ["Erika Musterfrau"]),
        ("Kunde: Erika Musterfrau, Kundennummer 30418", ["Erika Musterfrau"]),
        ("Ansprechpartnerin: Lena Beispiel", ["Lena Beispiel"]),
        ("Antragsteller: Mustermann, Max", ["Mustermann, Max"]),
        ("Von: Anna Muster <anna.muster@beispiel.invalid>", ["Anna Muster"]),
        ("An: Max Mustermann <max@test.invalid>", ["Max Mustermann"]),
        ("Familie Muster zieht um.", ["Muster"]),
        ("Herr van der Berg und Frau von Muster", ["van der Berg", "von Muster"]),
        ("Herr Max von Muster", ["Max von Muster"]),
        ("Herr M. Mustermann", ["M. Mustermann"]),
        ("Gruß, M. Mustermann", ["M. Mustermann"]),
        ("Viele Grüße\nA. Muster", ["A. Muster"]),
        ("MAX MUSTERMANN\nMusterweg 12\n1010 Wien", ["MAX MUSTERMANN"]),
        ("Danke, Herr Muster", ["Muster"]),
    ],
)
def test_find_names_in_labels_headers_and_name_forms(text: str, names: list[str]) -> None:
    assert _certain(text) == names


@pytest.mark.parametrize(
    "text",
    [
        "Kunde: Musterfirma GmbH",
        "Von: kundendienst@musterfirma.invalid",
        "Betreff: Termin verschieben",
        "Wien, Graz und Linz",
        "MUSTERFIRMA GMBH\nHauptplatz 1\n4020 Linz",
        "WICHTIGER HINWEIS\nBitte beachten",
        "Herr der Ringe läuft im Kino.",
    ],
)
def test_find_names_ignores_companies_and_other_labels(text: str) -> None:
    assert find_names(text) == []


def test_find_names_in_address_block_before_street_and_postal_code() -> None:
    text = "Max Mustermann\nBeispielgasse 3/7\n8010 Graz\n\nGraz, am 17.09.2026"

    assert _certain(text) == ["Max Mustermann"]


def test_find_names_ignores_line_without_following_street_and_postal_code() -> None:
    assert find_names("Beispielamt Für Abgaben\nGeschäftszahl 2026-AB-3391") == []


def _all(text: str) -> list[tuple[str, bool]]:
    return [(f.value, f.certain) for f in find_names(text)]


def test_find_names_marks_repeated_full_name_as_certain() -> None:
    text = "Herr Max Mustermann rief an. Max Mustermann bittet um Rückruf."

    assert _all(text) == [("Max Mustermann", True), ("Max Mustermann", True)]


def test_find_names_marks_repeated_name_part_as_uncertain() -> None:
    text = "Frau Erika Musterfrau schreibt. Erika bittet um Rückruf, Musterfrau auch."

    assert _all(text) == [("Erika Musterfrau", True), ("Erika", False), ("Musterfrau", False)]


def test_find_names_marks_repeated_single_word_name_as_uncertain() -> None:
    text = "Herr Klein hat angerufen. Klein ruft morgen an."

    assert _all(text) == [("Klein", True), ("Klein", False)]


def test_find_names_repeats_surname_from_surname_comma_first_name() -> None:
    text = "Antragsteller: Mustermann, Max\nMustermann ruft morgen an."

    assert _all(text) == [("Mustermann, Max", True), ("Mustermann", False)]


def test_find_names_does_not_mark_name_part_inside_longer_word() -> None:
    assert _all("Frau Muster schreibt an die Musterfirma.") == [("Muster", True)]


def test_find_names_marks_known_name_without_context_as_certain() -> None:
    assert [(f.value, f.certain) for f in find_names("Danke, Erika, für alles.", ["Erika"])] == [
        ("Erika", True)
    ]


def test_find_names_marks_part_of_known_full_name_as_uncertain() -> None:
    text = "Kunde: Erika Musterfrau. Erika ruft an."

    assert [(f.value, f.certain) for f in find_names(text, ["Erika Musterfrau"])] == [
        ("Erika Musterfrau", True),
        ("Erika", False),
    ]


def test_find_names_ignores_blank_known_names_and_strips_spaces() -> None:
    assert [f.value for f in find_names("Gruß an Huber.", ["", "  ", " Huber "])] == ["Huber"]


def test_find_names_does_not_mark_known_name_inside_longer_word() -> None:
    assert find_names("Die Musterfirma liefert.", ["Muster"]) == []


def test_find_names_reports_kind_and_position() -> None:
    text = "Herr Klein hat"

    [finding] = find_names(text)

    assert (finding.kind, finding.start, finding.end) == ("name", 5, 10)
    assert text[finding.start : finding.end] == finding.value
