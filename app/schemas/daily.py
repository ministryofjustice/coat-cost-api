from datetime import date

from pydantic import BaseModel, Field, model_validator


class DailyCostQueryParams(BaseModel):
    start_usage_date: date = Field(
        description="Start of the date range (inclusive), YYYY-MM-DD"
    )
    end_usage_date: date = Field(
        description="End of the date range (inclusive), YYYY-MM-DD"
    )

    account_name: str | None = Field(default=None, description="AWS account name.")
    region: str | None = Field(
        default=None, description="AWS region code, e.g. eu-west-2."
    )
    environment: str | None = Field(
        default=None, description="Environment, e.g. Production."
    )
    business_unit: str | None = Field(
        default=None,
        description="Business unit, e.g. HMPPS or Central Digital.",
    )
    application: str | None = Field(default=None, description="Application tag.")
    namespace: str | None = Field(
        default=None, description="Cloud Platform namespace tag."
    )
    service_area: str | None = Field(default=None, description="Service area tag.")
    owner: str | None = Field(default=None, description="Owner tag.")
    product_name: str | None = Field(default=None, description="AWS product name.")

    limit: int = Field(
        default=100, ge=1, le=1500, description="Maximum rows to return."
    )  # row-limiter via pydantic Field

    @model_validator(mode="after")
    def at_least_one_categorical_param(self) -> "DailyCostQueryParams":
        categorical_fields = [
            self.account_name,
            self.region,
            self.environment,
            self.business_unit,
            self.application,
            self.namespace,
            self.service_area,
            self.owner,
            self.product_name,
        ]
        if not any(categorical_fields):
            raise ValueError(
                "At least one categorical parameter is required: account_name, "
                "region, environment, business_unit, application, namespace, "
                "service_area, owner, product_name"
            )
        return self


class DailyCostRow(BaseModel):
    """One day's total cost. Only the dimensions used as filters are included."""

    usage_date: str = Field(description="Date of usage, YYYY-MM-DD.")
    total_daily_cost: str = Field(
        description="Total cost for the day in USD, as a decimal string.",
    )

    account_name: str | None = None
    product_region_code: str | None = None
    environment: str | None = None
    business_unit: str | None = None
    tag_application: str | None = None
    tag_namespace: str | None = None
    tag_service_area: str | None = None
    tag_owner: str | None = None
    product_name: str | None = None


class DailyCostResponse(BaseModel):
    account_name: str | None = None
    results: list[DailyCostRow]
