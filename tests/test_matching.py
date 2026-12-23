from types import SimpleNamespace
import json
from pathlib import Path

from app.services.matching import best_matches

COURSES = [SimpleNamespace(**c) for c in json.loads(
    (Path(__file__).parent.parent / "data" / "courses.json").read_text(encoding="utf-8"))]


def names(text):
    return [c.name for c in best_matches(COURSES, text)]


def test_english_and_arabic():
    assert names("python course") == ["Python Basics"]
    assert names("كورس البايثون") == ["Python Basics"]
    assert names("الانجليزي") == ["English Conversation"]
    assert names("تحليل البيانات") == ["Data Analysis"]


def test_unknown_course_matches_nothing():
    assert names("cooking") == []
    assert names("كورس") == []
