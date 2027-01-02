"""Rollenpaare je Kante im Personennetz (MCP-072), ohne Datenbank."""

from __future__ import annotations

from typing import Any

from ri_mcp.gds import _edge_details


def row(n: int, *found: tuple[int, str, str | None]) -> dict[str, Any]:
    """Zeile von EXAMPLES: Regest n mit (Person, Rolle, source) je Annotation."""
    return {
        "identifier": f"[RI XIII] H. 4 n. {n}", "exchangeIdentifier": None, "urn": None, "url": f"https://ri/{n}",
        "found": [{"id": i, "role": role, "source": source} for i, role, source in found],
    }


def pairs(rows: list[dict[str, Any]], edge: tuple[int, int] = (1, 2)) -> list[tuple]:
    _, roles = _edge_details(rows, [edge])[edge]
    return [(r.source_role, r.source_origin, r.target_role, r.target_origin, r.count) for r in roles]


def test_roles_line_up_with_source_and_target_in_any_row_order():
    a, b = (1, "empfaenger", None), (2, "relator", "llm")
    assert pairs([row(1, a, b), row(2, b, a)]) == [("empfaenger", "register", "relator", "llm", 2)]


def test_llm_role_replaces_register_role_per_person_and_regest():
    rows = [
        row(1, (1, "nennung", None), (1, "petitioner", "llm"), (2, "nennung", None)),
        row(2, (1, "nennung", None), (2, "nennung", None)),
    ]
    assert pairs(rows) == [
        ("nennung", "register", "nennung", "register", 1),
        ("petitioner", "llm", "nennung", "register", 1),
    ]


def test_several_roles_count_each_pair_once_per_regest():
    rows = [
        row(1, (1, "petitioner", "llm"), (1, "beneficiary", "llm"), (1, "beneficiary", "llm"), (2, "relator", "llm")),
        row(2, (1, "beneficiary", "llm"), (2, "relator", "llm")),
    ]
    # Zwei gemeinsame Regesten, die Paare zählen zusammen drei.
    assert pairs(rows) == [("beneficiary", "llm", "relator", "llm", 2), ("petitioner", "llm", "relator", "llm", 1)]


def test_at_most_three_pairs_with_deterministic_tie_break():
    rows = [
        row(n, (1, role, "llm"), (2, "relator", "llm"))
        for n, role in enumerate(["petitioner", "payer", "commissioned", "affected", "petitioner"])
    ]
    expected = [("petitioner", 2), ("affected", 1), ("commissioned", 1)]
    for order in (rows, rows[::-1]):
        assert [(p[0], p[4]) for p in pairs(order)] == expected


def test_only_requested_edges_get_details():
    rows = [row(1, (1, "nennung", None), (2, "nennung", None), (3, "nennung", None))]
    details = _edge_details(rows, [(1, 3)])
    assert set(details) == {(1, 3)}
    assert [r.identifier for r in details[1, 3][0]] == ["[RI XIII] H. 4 n. 1"]
