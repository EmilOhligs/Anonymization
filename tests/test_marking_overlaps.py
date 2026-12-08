from placeholder_bridge.marking import Finding, find_patterns, resolve_overlaps


def _f(kind: str, start: int, end: int) -> Finding:
    return Finding(kind=kind, start=start, end=end, value="x" * (end - start))


def test_resolve_overlaps_returns_empty_list_for_no_findings() -> None:
    assert resolve_overlaps([]) == []


def test_resolve_overlaps_sorts_non_overlapping_findings_by_start() -> None:
    a, b = _f("email", 10, 20), _f("phone", 0, 5)

    assert resolve_overlaps([a, b]) == [b, a]


def test_resolve_overlaps_keeps_longer_finding() -> None:
    short, long = _f("phone", 5, 15), _f("iban", 0, 27)

    assert resolve_overlaps([short, long]) == [long]


def test_resolve_overlaps_drops_finding_overlapping_two_kept_ones() -> None:
    a, b, c = _f("iban", 0, 10), _f("phone", 8, 12), _f("email", 11, 20)

    assert resolve_overlaps([b, c, a]) == [a, c]


def test_resolve_overlaps_prefers_earlier_start_at_equal_length() -> None:
    first, second = _f("date", 0, 10), _f("svnr", 5, 15)

    assert resolve_overlaps([second, first]) == [first]


def test_resolve_overlaps_keeps_touching_findings() -> None:
    a, b = _f("email", 0, 5), _f("phone", 5, 10)

    assert resolve_overlaps([b, a]) == [a, b]


def test_find_patterns_reports_iban_without_phone_inside_it() -> None:
    text = "IBAN DE89 3704 0044 0532 0130 00 bitte"

    assert [f.kind for f in find_patterns(text)] == ["iban"]
