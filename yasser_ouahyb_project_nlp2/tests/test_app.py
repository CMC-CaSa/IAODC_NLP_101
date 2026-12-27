"""Sector and language detection.

Run from this project's folder:  python -m pytest tests
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app  # noqa: E402


@pytest.mark.parametrize("question, sector", [
    ("formations en cuisine", "tourisme"),        # "ui" is inside "cuisine"
    ("formation commerciale", "gestion"),         # "ia" is inside "commerciale"
    ("formations en construction", "batiment"),
    ("génie civil", "batiment"),
    ("Électromécanique", "industrie"),
    ("formations industrielles", "industrie"),
    ("formation hôtellerie", "tourisme"),
    ("formations digitales", "digital"),
    ("formation IA", "digital"),
    ("supply chain", "transport"),
    ("شنو شعب البناء", "batiment"),
    ("التكوينات في الصناعة", "industrie"),
    ("تكوينات السياحة", "tourisme"),
    ("formation en médecine", None),
    ("quelle spécialité ?", None),
])
def test_detect_sector(question, sector):
    assert app.detect_sector(question) == sector


@pytest.mark.parametrize("sector", app.SECTORS)
def test_every_sector_has_formations(sector):
    assert 0 < len(app.formations_in(sector)) < len(app.formations_data)


def test_answer_names_the_right_sector():
    answer = app.get_formations_response("fr", "formations en construction")
    assert "Bâtiment et Travaux Publics" in answer and "2 formation(s)" in answer
    assert "21 formations" in app.get_formations_response("fr", "formation en médecine")


@pytest.mark.parametrize("question, language", [
    ("Quelles sont les formations de la CMC ?", "fr"),
    ("À la fin de la formation, quel diplôme ?", "fr"),
    ("What programs does the CMC offer?", "en"),
    ("شنو هي CMC", "ar"),
    ("fin kayna CMC", "ar"),
    ("fin jat cmc", "ar"),
    ("salam", "ar"),
])
def test_detect_language(question, language):
    assert app.detect_language(question) == language
