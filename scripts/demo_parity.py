"""Check the browser rules of the demo (docs/demo/rules.js) against the Python rules.

Usage: python scripts/demo_parity.py
Runs every synthetic case through find_all (Python, no model) and through rules.js (Node.js),
compares kind, start, end and certainty of every finding and writes docs/demo/parity.json.
Needs ``node`` on the PATH. All texts are synthetic.
"""

import itertools
import json
import shutil
import subprocess
import sys
from pathlib import Path

from placeholder_bridge.marking import find_all

ROOT = Path(__file__).resolve().parent.parent
RULES_JS = ROOT / "docs" / "demo" / "rules.js"
REPORT = ROOT / "docs" / "demo" / "parity.json"
GENERATED_BY = "scripts/demo_parity.py"

PEOPLE = [
    ("Anna", "Berger"),
    ("Jonas", "Lindner"),
    ("Maria", "Hofstätter"),
    ("Lukas", "Weber-Graf"),
    ("Sophie", "van der Linde"),
]
PLACES = [
    ("Lindengasse 14", "1070 Wien"),
    ("Hauptstraße 3/2", "8010 Graz"),
    ("Am Mühlbach 7", "D-80331 München"),
    ("Rosenweg 21a", "4020 Linz"),
    ("Bahnhofstrasse 9", "CH-8001 Zürich"),
]
CONTACTS = [
    ("anna.berger@example.org", "+43 1 234 5678", "DE89 3704 0044 0532 0130 00"),
    ("j.lindner@example.net", "0664 123 45 67", "AT61 1904 3002 3457 3201"),
    ("m.hofstaetter@example.com", "+49 (0) 30 1234567", "CH93 0076 2011 6238 5295 7"),
    ("lukas@example.at", "0316 / 87 65 43", "AT61 1904 3002 3457 3202"),
    ("sophie.vdl@example.de", "0049 89 9876543", "DE89370400440532013000"),
]
DATES = ["12.03.2024", "1. Jänner 2025", "29.2.2023", "7. Oktober 2024", "31.12.2025"]
TEMPLATES = [
    "Sehr geehrte Frau {first} {last},\n\nvielen Dank für Ihre Nachricht vom {date}.\n"
    "Mit freundlichen Grüßen\n\n{first2} {last2}",
    "Von: {first} {last} <{email}>\nAn: Vereinsvorstand\n\nHallo, bitte ruf mich unter "
    "{phone} an.\nLG {first} {last}",
    "{first} {last}\n{street}\n{postal}\n\nAntrag auf Mitgliedschaft im Sportverein",
    "Name: {last}, {first}\nAnschrift: {street}, {postal}\nGeburtsdatum: {date}",
    "Bitte überweisen Sie den Beitrag auf das Konto {iban}. Rückfragen an {email}.",
    "Liebe Grüße an Herrn Dr. {first2} {last2}, wir sehen uns am {date} in {postal}.",
    "Antragsteller: {first} {last}\nSozialversicherungsnummer: 1237 010180\nTelefon: {phone}",
    "Die Behörde bestätigt den Eingang am {date}. Zustellung an {street}, {postal}.",
    "{caps}\n{street}\n{postal}\n\nEinladung zum Nachbarschaftsfest",
    "Paket bitte an {first} {last}, c/o Gemeindebücherei Nord, {street}, {postal} schicken.",
    "Hi {first}, treffen wir uns am {date}? Meine neue Nummer: {phone}. Grüße, {first2}",
    "Familie {last} wohnt seit 2019 am {street_weak}. Kontakt: {email}, {phone}.",
]


def synthetic_cases() -> list[str]:
    """Return the synthetic test texts, the same on every run."""
    texts = []
    for t, i in itertools.product(range(len(TEMPLATES)), range(len(PEOPLE))):
        first, last = PEOPLE[i]
        first2, last2 = PEOPLE[(i + 2) % len(PEOPLE)]
        street, postal = PLACES[(i + t) % len(PLACES)]
        email, phone, iban = CONTACTS[(i + t) % len(CONTACTS)]
        texts.append(
            TEMPLATES[t].format(
                first=first,
                last=last,
                first2=first2,
                last2=last2,
                street=street,
                street_weak=PLACES[i][0].replace("gasse", "weg").replace("straße", "platz"),
                postal=postal,
                email=email,
                phone=phone,
                iban=iban,
                date=DATES[(i + t) % len(DATES)],
                caps=f"{first.upper()} {last.split()[-1].upper()}",
            )
        )
    return texts


def _plain(findings: list[dict]) -> list[dict]:
    return [{k: f[k] for k in ("kind", "start", "end", "certain")} for f in findings]


def python_findings(texts: list[str]) -> list[list[dict]]:
    return [_plain([f.__dict__ for f in find_all(t)]) for t in texts]


def _node(function: str, texts: list[str]) -> list:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("node is needed to run docs/demo/rules.js")
    script = (
        f"const r = require({json.dumps(str(RULES_JS))});"
        "let s = ''; process.stdin.on('data', d => s += d);"
        "process.stdin.on('end', () => process.stdout.write(JSON.stringify("
        f"JSON.parse(s).map(t => {function}))));"
    )
    out = subprocess.run(
        [node, "-e", script], input=json.dumps(texts), capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


def browser_findings(texts: list[str]) -> list[list[dict]]:
    return [_plain(f) for f in _node("r.findAll(t)", texts)]


def browser_pseudonymize(texts: list[str]) -> list:
    return _node("r.pseudonymize(t, r.findAll(t))", texts)


def compare(a: list[list[dict]], b: list[list[dict]]) -> int:
    """Return the number of cases whose findings differ."""
    return sum(x != y for x, y in zip(a, b, strict=True))


def write_report(path: Path, cases: int, mismatches: int) -> None:
    data = {
        "cases": cases,
        "mismatches": mismatches,
        "generated_by": GENERATED_BY,
        "rules": "find_all without a model",
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    texts = synthetic_cases()
    mismatches = compare(python_findings(texts), browser_findings(texts))
    write_report(REPORT, len(texts), mismatches)
    print(f"{len(texts)} cases, {mismatches} mismatches")
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
