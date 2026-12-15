"""이름·코드 검색 점수. 높을수록 앞에 둔다(0 은 맞지 않음)."""

import re

_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    return _SPACES.sub("", text).casefold()


def score(query: str, code: str, names: tuple[str, ...]) -> int:
    """query 는 normalize 한 값. 코드 일치 > 코드 앞부분 > 이름 일치 > 이름 앞부분 > 이름 포함"""
    bare_code = normalize(code.split(".", 1)[0])
    if query in (normalize(code), bare_code):
        return 100
    if bare_code.startswith(query):
        return 80
    best = 0
    for name in map(normalize, names):
        if name == query:
            best = max(best, 70)
        elif name.startswith(query):
            best = max(best, 60)
        elif query in name:
            best = max(best, 40)
    return best
