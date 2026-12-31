"""Dictionary skill extraction, used when Gemini is unavailable.

Run from the backend folder:  python -m pytest tests
"""

import importlib.util
from pathlib import Path

import pytest

# Loaded from its file: the other tests replace this module with a fake one.
_path = Path(__file__).resolve().parents[1] / "app" / "services" / "skill_extractor.py"
_spec = importlib.util.spec_from_file_location("real_skill_extractor", _path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)


@pytest.mark.parametrize("text, skills", [
    ("JavaScript developer", {"JavaScript"}),
    ("Excellent communication, scalable systems, expression of interest", set()),
    ("Trusted partner, digital marketing", set()),
    ("C++, C# and Python.", {"C++", "C#", "Python"}),
    ("C++17", {"C++"}),
    ("Python3, HTML5/CSS3", {"Python", "HTML", "CSS"}),
    ("ReactJS, Node.js, VueJS, Postgres, k8s", {"React", "Node.js", "Vue", "PostgreSQL", "Kubernetes"}),
    ("REST APIs", {"REST API", "Api"}),
    ("R&D manager, ready to go", set()),
    ("R, Go", {"R", "Go"}),
    ("j'ai travaillé en apprentissage automatique", {"Machine Learning"}),
])
def test_dictionary_skills(text, skills):
    assert _module.extract_skills_dictionary(text) == skills
