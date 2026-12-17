import pytest
from httpx import AsyncClient
from botocore.exceptions import ClientError

DAILY_URL = "/api/v1/cloud-cost/daily"
VALID_PARAMS = {
    "start_usage_date": "2026-11-01",
    "end_usage_date": "2026-11-02",
    "business_unit": "OCTO",
}


@pytest.mark.asyncio
async def test_daily_returns_rows(client: AsyncClient, auth_headers, fake_athena) -> None:
    fake_athena.get_daily_cost.return_value = [
        {"business_unit": "OCTO", "usage_date": "2026-11-01", "total_daily_cost": "14.34"},
    ]

    response = await client.get(DAILY_URL, params=VALID_PARAMS, headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {
        "results": [
            {
                "business_unit": "OCTO",
                "usage_date": "2026-11-01",
                "total_daily_cost": "14.34",
            }
        ],
    }
    fake_athena.get_daily_cost.assert_awaited_once()


@pytest.mark.asyncio
async def test_daily_without_filters_returns_422(client: AsyncClient, auth_headers) -> None:
    params = {"start_usage_date": "2026-11-01", "end_usage_date": "2026-11-02"}

    response = await client.get(DAILY_URL, params=params, headers=auth_headers)
    assert response.status_code == 422
    assert "At least one categorical parameter is required" in response.text


@pytest.mark.asyncio
async def test_daily_returns_generic_500_when_query_fails(
    client: AsyncClient, auth_headers, fake_athena
) -> None:
    fake_athena.get_daily_cost.side_effect = RuntimeError("internal detail")

    response = await client.get(DAILY_URL, params=VALID_PARAMS, headers=auth_headers)

    assert response.status_code == 500
    assert response.json() == {"error": "Failed to retrieve data"}
    assert "internal detail" not in response.text


@pytest.mark.asyncio
async def test_daily_returns_generic_502_on_aws_error(
    client: AsyncClient, auth_headers, fake_athena
) -> None:
    fake_athena.get_daily_cost.side_effect = ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "internal detail"}},
        "StartQueryExecution",
    )

    response = await client.get(DAILY_URL, params=VALID_PARAMS, headers=auth_headers)

    assert response.status_code == 502
    assert response.json() == {"error": "AWS service error"}
    assert "internal detail" not in response.text


@pytest.mark.asyncio
async def test_daily_returns_500_when_athena_row_is_invalid(
    client: AsyncClient, auth_headers, fake_athena
) -> None:
    fake_athena.get_daily_cost.return_value = [{"total_daily_cost": "1.00"}]  # no usage_date

    response = await client.get(DAILY_URL, params=VALID_PARAMS, headers=auth_headers)
    assert response.status_code == 500
    assert response.json() == {"error": "Failed to retrieve data"}