"""금액선 계산식 목록(ADR 0005 레지스트리) — 화면이 켜고 끌 계산식과 파라미터 범위를 여기서 받는다."""

from fastapi import APIRouter

from app.analysis import formulas
from app.services.chart.schemas import FormulaOut, FormulaParamOut

router = APIRouter(prefix="/api", tags=["formulas"])


@router.get("/formulas", response_model=list[FormulaOut])
def list_formulas() -> list[FormulaOut]:
    return [
        FormulaOut(
            name=f.name,
            version=f.version,
            title=f.title,
            params=[
                FormulaParamOut(
                    name=p.name,
                    default=p.default,
                    min=p.min,
                    max=p.max,
                    integer=p.integer,
                    description=p.description,
                )
                for p in f.params
            ],
        )
        for f in formulas.all_formulas()
    ]
