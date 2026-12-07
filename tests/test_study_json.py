"""Tests for JSON salvage parsing and validation in study.py."""

import pytest

from backend.services.study import parse_json_array, validate


def test_parse_json_array_clean_and_fenced():
    raw = 'Here are your cards:\n```json\n[{"front": "Q1", "back": "A1"},]\n```'
    parsed = parse_json_array(raw)
    assert parsed == [{"front": "Q1", "back": "A1"}]


def test_parse_json_array_salvages_truncated_list():
    raw = (
        '[{"front": "Sun", "back": "G-type star"}, '
        '{"front": "Mars", "back": "Red Planet"}, '
        '{"front": "Jupiter", "back": "Truncated...'
    )
    parsed = parse_json_array(raw)
    assert parsed == [
        {"front": "Sun", "back": "G-type star"},
        {"front": "Mars", "back": "Red Planet"},
    ]


def test_parse_json_array_salvages_around_broken_entry():
    raw = (
        '[{"front": "A", "back": "1"}, '
        '{"front": "broken", "back": unquoted}, '
        '{"front": "B", "back": "2"}]'
    )
    parsed = parse_json_array(raw)
    assert parsed == [
        {"front": "A", "back": "1"},
        {"front": "B", "back": "2"},
    ]


def test_parse_json_array_raises_when_nothing_salvageable():
    with pytest.raises(ValueError):
        parse_json_array("No JSON objects here at all.")


def test_validate_flashcards_and_quiz():
    cards = validate("flashcards", [
        {"front": " Term ", "back": " Def "},
        {"front": "", "back": "Missing front"},
        "not a dict",
    ])
    assert cards == [{"front": "Term", "back": "Def"}]

    quiz = validate("quiz", [
        {"question": "2+2?", "options": ["3", "4", "5", "6"], "answer": 1, "why": "Math"},
        {"question": "Bad index", "options": ["a", "b"], "answer": 5},
        {"question": "Too few", "options": ["only one"], "answer": 0},
    ])
    assert len(quiz) == 1
    assert quiz[0]["answer"] == 1
