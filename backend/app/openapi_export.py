"""OpenAPI 문서를 파일로 내보낸다. 프론트가 이 파일로 API 타입을 만든다(frontend: pnpm api:generate).

uv run python -m app.openapi_export ../frontend/src/lib/api/generated/openapi.json
uv run python -m app.openapi_export --check ../frontend/src/lib/api/generated/openapi.json   # 다르면 1(CI)
"""

import argparse
import json
import sys
from pathlib import Path

from app.core.config import Settings
from app.main import create_app


def render() -> str:
    # 환경(.env·키 유무)에 따라 문서가 달라지지 않게 기본 설정으로 만든다
    schema = create_app(Settings(_env_file=None)).openapi()
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--check", action="store_true", help="파일이 지금 문서와 같은지만 본다")
    args = parser.parse_args(argv)
    text = render()
    if args.check:
        if not args.path.exists() or args.path.read_text("utf-8") != text:
            print(
                f"{args.path} 가 지금 API 와 다르다. frontend 에서 'pnpm api:generate' 로 다시 만든다",
                file=sys.stderr,
            )
            return 1
        return 0
    args.path.parent.mkdir(parents=True, exist_ok=True)
    args.path.write_text(text, "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
