"""로그인한 사람이 적어 둔 것의 모양. 화면(frontend/src/lib)이 브라우저에 두는 JSON 과 같고, 상한도 그쪽에 맞춘다."""

from collections.abc import Mapping
from datetime import date
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
)

WATCHLIST_MAX = 40
HOLDINGS_MAX = 40
PRICES_PER_SYMBOL_MAX = 10
NOTES_MAX = 200
SALES_MAX = 1000
MEMO_CHARS = 20
NOTE_CHARS = 500
# 화면에는 상한이 없다. 실제로 쓰는 것보다 넉넉히 둔다
PRICED_SYMBOLS_MAX = 1000
NAME_CHARS = 200
SALE_ID_CHARS = 100

BODY_BYTES = 1024 * 1024
VERSION_MAX = 2**31 - 1  # DB 의 integer


class Kind(StrEnum):
    WATCHLIST = "watchlist"
    MY_PRICES = "my_prices"
    HOLDINGS = "holdings"
    NOTES = "notes"
    SALES = "sales"


def _storable(raw: object) -> object:
    """jsonb 에 넣을 수 없는 글자를 바꾼다. 화면이 글자 수로 자르면 이모지가 반만 남을 수 있다"""
    if not isinstance(raw, str):
        return raw
    text = raw.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return text.replace("\0", "\ufffd")


def _real_day(text: str) -> str:
    date.fromisoformat(text)
    return text


Text = Annotated[str, BeforeValidator(_storable)]
Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9.\-=^]{1,20}$")]
Name = Annotated[Text, Field(max_length=NAME_CHARS)]
Amount = Annotated[float, Field(gt=0)]
Day = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]


class Shape(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class WatchItem(Shape):
    code: Code
    name: Name


class MyPrice(Shape):
    price: Amount
    memo: Annotated[Text, Field(max_length=MEMO_CHARS)]
    from_: float | None = Field(None, alias="from")  # 적을 때의 종가. 예전에 적은 것에는 없다
    alert: Literal["open", "closed"] | None = None


class Holding(Shape):
    code: Code
    name: Name
    quantity: Amount
    price: Amount


class Sale(Shape):
    id: Annotated[Text, Field(min_length=1, max_length=SALE_ID_CHARS)]
    code: Code
    name: Name
    date: Annotated[Day, AfterValidator(_real_day)]
    quantity: Amount
    cost: Amount
    price: Amount


type Watchlist = Annotated[list[WatchItem], Field(max_length=WATCHLIST_MAX)]
SymbolPrices = Annotated[list[MyPrice], Field(max_length=PRICES_PER_SYMBOL_MAX)]
type MyPrices = Annotated[dict[Code, SymbolPrices], Field(max_length=PRICED_SYMBOLS_MAX)]
type Holdings = Annotated[list[Holding], Field(max_length=HOLDINGS_MAX)]
Note = Annotated[Text, Field(max_length=NOTE_CHARS)]
type Notes = Annotated[dict[Code, Note], Field(max_length=NOTES_MAX)]
type Sales = Annotated[list[Sale], Field(max_length=SALES_MAX)]

SHAPES: Mapping[Kind, TypeAdapter[Any]] = {
    Kind.WATCHLIST: TypeAdapter(Watchlist),
    Kind.MY_PRICES: TypeAdapter(MyPrices),
    Kind.HOLDINGS: TypeAdapter(Holdings),
    Kind.NOTES: TypeAdapter(Notes),
    Kind.SALES: TypeAdapter(Sales),
}


def clean(kind: Kind, value: object) -> Any:
    """저장할 JSON. 모양이 틀리면 ValidationError 이고, 거기에는 적어 둔 것이 들어 있다"""
    shape = SHAPES[kind]
    return shape.dump_python(shape.validate_python(value), by_alias=True, exclude_unset=True)


class Entry[T](BaseModel):
    """저장한 적이 없으면 value 는 null, version 은 0 이다"""

    value: T | None
    version: int


class Change(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: UUID = Field(
        strict=False
    )  # 화면이 아는 사람. 다른 탭에서 다른 계정으로 바꿨으면 그 계정에 섞이지 않게
    value: Any  # 종류마다 다른 모양은 clean 이 본다
    version: int = Field(ge=0, le=VERSION_MAX)  # 읽었던 것. 처음이면 0


class UserDataEntries(BaseModel):
    watchlist: Entry[Watchlist]
    my_prices: Entry[MyPrices]
    holdings: Entry[Holdings]
    notes: Entry[Notes]
    sales: Entry[Sales]
