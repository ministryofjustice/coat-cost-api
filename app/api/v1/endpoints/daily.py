from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import ValidationError

from app.schemas.daily import DailyCostQueryParams, DailyCostResponse, DailyCostRow
from app.services.athena import AthenaService, get_athena_service

router = APIRouter()


@router.get(
    "/cloud-cost/daily",
    response_model=DailyCostResponse,
    response_model_exclude_none=True,
)
async def get_daily_cost(
    params: Annotated[DailyCostQueryParams, Query()],
    athena_service: AthenaService = Depends(get_athena_service),
) -> DailyCostResponse:
    """Returns daily cost totals for a date range.

    At least one filter is required alongside the dates: account_name, region,
    environment, business_unit, application, namespace, service_area, owner
    or product_name. Filters are exact, case-sensitive matches.
    """
    raw_rows = await athena_service.get_daily_cost(params)
    try:
        rows = [DailyCostRow.model_validate(row) for row in raw_rows]
    except ValidationError as exc:
        raise RuntimeError(
            "Athena returned rows that don't match DailyCostRow"
        ) from exc

    return DailyCostResponse(
        account_name=params.account_name,
        results=rows,
    )
