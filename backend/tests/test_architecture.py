"""폴더가 서로 부르는 방향(AGENTS.md 의 구조). 어기면 순환이 생기거나 계산식이 바깥을 알게 된다."""

import ast
from pathlib import Path

import pytest

APP = Path(__file__).parents[1] / "app"
BASE = {"app.core", "app.analysis", "app.market"}
SERVICES = BASE | {"app.services"}
# 폴더 → 부를 수 있는 다른 폴더. 위에 있는 것만 적어 순환이 없다. 폴더를 더하면 여기에 한 줄을 넣는다
ALLOWED: dict[str, set[str]] = {
    "app.core": set(),
    "app.analysis": set(),
    "app.market": {"app.core"},
    "app.services": BASE,  # 바로 아래의 파일(latest, params)
    "app.services.chart": SERVICES,
    "app.services.company": SERVICES | {"app.services.chart"},
    "app.services.market": SERVICES | {"app.services.chart", "app.services.company"},
    "app.services.economy": SERVICES,
    "app.user": {"app.core"},
    "app.visit": {"app.core", "app.user", "app.services"},
    "app.community": {"app.core", "app.user", "app.services"},
    "app.push": {
        "app.core",
        "app.user",
        "app.market",
        "app.services.company",
        "app.services.market",
    },
}
ENTRY = {"app.desktop", "app.migrations"}  # 앱을 켜는 쪽이라 무엇이든 부른다
OUTSIDE = {"fastapi", "starlette", "sqlalchemy", "httpx2", "yfinance"}  # 계산식이 모르는 것


def folder(module: str) -> str | None:
    """module 이 든 폴더 가운데 가장 안쪽"""
    parents = [name for name in ALLOWED if module == name or module.startswith(f"{name}.")]
    return max(parents, key=len, default=None)


def imported(module: str, source: str) -> list[str]:
    """불러온 것의 전체 이름. "from ." 도 풀어 쓴다"""
    names = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            package = module.split(".")[: -node.level] if node.level else []
            origin = ".".join([*package, *([node.module] if node.module else [])])
            names += [f"{origin}.{alias.name}" for alias in node.names]
    return names


def violations(module: str, source: str) -> list[str]:
    own = folder(module)
    if own is None:
        return []
    return [
        name
        for name in imported(module, source)
        if (name.split(".")[0] == "app" and folder(name) not in ALLOWED[own] | {own})
        or (own == "app.analysis" and name.split(".")[0] in OUTSIDE)
    ]


def test_imports_go_one_way() -> None:
    found = {
        module: wrong
        for path in APP.rglob("*.py")
        if (
            wrong := violations(
                module := ".".join(("app", *path.relative_to(APP).with_suffix("").parts)),
                path.read_text("utf-8"),
            )
        )
    }
    assert found == {}


def test_every_folder_has_a_rule() -> None:
    folders = {
        f"app.{path.parent.relative_to(APP).as_posix().replace('/', '.')}"
        for pattern in ("*/*.py", "services/*/*.py")
        for path in APP.glob(pattern)
    }
    assert folders == set(ALLOWED) | ENTRY


def test_rules_have_no_cycle() -> None:
    seen: set[str] = set()
    for name, allowed in ALLOWED.items():
        assert allowed <= seen, name
        seen.add(name)


@pytest.mark.parametrize(
    ("module", "source"),
    [
        ("app.analysis.monthly", "from app.market import http"),
        ("app.analysis.monthly", "import yfinance as yf"),
        ("app.market.http", "from app.services.chart.chart import ChartService"),
        ("app.market.http", "def f():\n    from app import main"),
        ("app.services.latest", "from app.services.chart import chart"),
        ("app.services.chart.chart", "from app.services import market"),
        ("app.services.latest", "from .chart import chart"),
        ("app.user.auth", "from ..market import http"),
    ],
)
def test_wrong_direction_is_found(module: str, source: str) -> None:
    assert len(violations(module, source)) == 1
