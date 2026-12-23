"""Which course does the student mean? Plain Python, so it is easy to test."""
import re

IGNORED = {"course", "courses", "the", "كورس", "كورسات", "دورة", "دوره"}


def normalize(word: str) -> str:
    """Lower case, one shape for alef, and no Arabic "ال": "الإنجليزية" -> "انجليزيه"."""
    word = re.sub("[أإآ]", "ا", word.lower()).replace("ة", "ه")
    return word.removeprefix("ال") if len(word) > 4 else word


def words(text: str) -> set[str]:
    found = {normalize(w) for w in re.findall(r"\w+", text)}
    return {w for w in found if len(w) >= 2} - {normalize(w) for w in IGNORED}


def best_matches(courses: list, text: str) -> list:
    """The courses that share the most whole words with the text. Empty if none shares any."""
    asked = words(text)
    scores = [(len(asked & words(f"{c.name} {c.name_ar} {c.keywords}")), c) for c in courses]
    top = max((score for score, _ in scores), default=0)
    return [c for score, c in scores if score == top and top > 0]
