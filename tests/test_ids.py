from motorsport_calendar.ids import ID_LENGTH, make_event_id


def test_id_is_deterministic_and_fixed_length() -> None:
    a = make_event_id("f1", 2026, 13, "race")
    assert a == make_event_id("f1", 2026, 13, "race")
    assert len(a) == ID_LENGTH
    assert all(c in "0123456789abcdef" for c in a)


def test_id_is_pinned() -> None:
    # Pinning guards against accidental changes to the canonical key format, which would
    # silently orphan every stored row on the next ingestion.
    assert make_event_id("f1", 2026, 13, "race") == "565ac5b84e5b2797"


def test_id_normalizes_case_and_whitespace() -> None:
    assert make_event_id(" F1 ", 2026, 1, " Race ") == make_event_id("f1", 2026, 1, "race")


def test_sessions_sharing_a_type_get_distinct_ids() -> None:
    # MotoGP Q1 and Q2 are both "qualifying": the session_key keeps them apart.
    assert make_event_id("motogp", 2026, 7, "q1") != make_event_id("motogp", 2026, 7, "q2")


def test_every_key_component_matters() -> None:
    base = make_event_id("f1", 2026, 1, "race")
    assert base != make_event_id("motogp", 2026, 1, "race")
    assert base != make_event_id("f1", 2027, 1, "race")
    assert base != make_event_id("f1", 2026, 2, "race")
    assert base != make_event_id("f1", 2026, 1, "sprint")


def test_ambiguous_concatenation_is_avoided() -> None:
    # Separator prevents ("f1", 2026, 11, ...) and ("f1", 20261, 1, ...) style collisions.
    assert make_event_id("f1", 2026, 11, "race") != make_event_id("f1", 202, 611, "race")
