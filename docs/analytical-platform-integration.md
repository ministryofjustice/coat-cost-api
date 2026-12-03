# Analytical Platform (AP) data integration

The COAT Cost API reads its cost data from Athena in the Analytical Platform (AP). It does this by assuming an IAM role that AP created for it.

This page covers how that is set up for this API, how the app uses it, and how to test and maintain it. For the general process for any app, see
[ADR 01 - Integration of web applications with data in AP](https://cloud-optimisation-and-accountability.justice.gov.uk/documentation/team-information/internal-processes/webapp-ap-integration.html).
The [AP user guidance](https://user-guidance.analytical-platform.service.justice.gov.uk/apps/static-app.html) is the source of truth for AP's side of the process. If anything here differs from it, follow AP’s guidance.

## How it works

```
pod (service account coat-cost-api-<env>)
  -> IRSA role in the Cloud Platform account (picked up automatically by the AWS SDK)
  -> sts:AssumeRole on the AP role alpha_app_coat-cost-api (done by the app)
  -> Athena in AP (eu-west-1), database cloud_optimisation_datamarts
```

Three separate permissions make this work. All three are needed:

| Permission | Where it is set |
|---|---|
| Our IRSA role may assume the AP role | `resources/iam.tf` and `resources/irsa.tf` in `coat-cost-api-dev` and `coat-cost-api-prod` in [cloud-platform-environments](https://github.com/ministryofjustice/cloud-platform-environments) repo |
| The AP role trusts our IRSA roles | "Access via Cloud Platform" on the `coat-cost-api` webapp page in AP's [Control Panel](https://controlpanel.services.analytical-platform.service.justice.gov.uk/webapps/) |
| The AP role can read the databases | `project_access/coat_cost_api_app.yaml` and the `alpha_app_coat-cost-api` entry in `scripts/db_app_policies.py` in [data-engineering-database-access](https://github.com/moj-analytical-services/data-engineering-database-access) repo|

## What is set up

### AP webapp

- One webapp, `coat-cost-api`, registered in [data-platform-support #1750](https://github.com/ministryofjustice/data-platform-support/issues/1750).
  It covers both dev and prod, so both environments share the AP role `alpha_app_coat-cost-api`.
- The webapp and role are named after the repository, not the name in the registration form.
- `analytics-hq` has Admin on this repository, which AP needs.
- [Access via Cloud Platform](https://controlpanel.services.analytical-platform.service.justice.gov.uk/webapps/428/) lists the IRSA role for both `coat-cost-api-dev` and `coat-cost-api-prod`.
- The repository has no GitHub environments, so Control Panel did not write `APP_ROLE_ARN` or `IP_RANGES` secrets. This API do not use them: the role ARN is set in our Helm values.
- We do not use AP's deploy workflows or an Auth0 client. The API is deployed with our own workflows and Helm chart. It is called by other services, not by people in a browser, so an Auth0 client is not needed.

### Cloud Platform

In each namespace, `resources/iam.tf` defines a policy (`<namespace>-athena-assume-role`) allowing `sts:AssumeRole` on the AP role.
It is attached to the IRSA module in `resources/irsa.tf` under `role_policy_arns.athena`.

### Data Engineering

The role has read-only access to:

- `cloud_optimisation_datamarts` (used by the API)
- `cloud_optimisation_derived`
- `cloud_optimisation_datamarts_dev_dbt`
- `cloud_optimisation_derived_dev_dbt`

The derived and `_dev_dbt` databases are for upcoming work, such as supporting the showback report and testing new models in dev.

## Configuration

All settings are in `app/core/config.py` and can be set with environment variables.

| Setting | Env var | Default | Dev and prod (Helm) |
|---|---|---|---|
| `athena_role_arn` | `ATHENA_ROLE_ARN` | unset | the AP role ARN |
| `athena_region` | `ATHENA_REGION` | unset (falls back to `aws_region`) | `eu-west-1` |
| `athena_database` | `ATHENA_DATABASE` | `cur_v2_database` | `cloud_optimisation_datamarts` |
| `athena_output_base` | `ATHENA_OUTPUT_BASE` | unset | the AP Athena query results bucket |
| `athena_role_session_name` | `ATHENA_ROLE_SESSION_NAME` | `coat-cost-api` | default |
| `athena_workgroup` | `ATHENA_WORKGROUP` | `primary` | default |

The values for each environment are in `helm/coat-cost-api/values-dev.yaml` and `values-prod.yaml`.

`ATHENA_ROLE_ARN` is the switch:

- **Unset:** the app uses its own AWS credentials (an SSO profile locally) with the COAT account's database, bucket and region. This is how it runs locally.
- **Set:** the app assumes the AP role and queries AP. `ATHENA_OUTPUT_BASE` must also be set, or the first query fails with a clear error.

## How the app uses the role

All of this is in `AthenaService` in `app/services/athena.py`.

- **One shared service.** `get_athena_service()` is cached with `lru_cache` and used as a FastAPI dependency, so every request shares one `AthenaService`. This is what lets the credentials be cached.
- **Assuming the role.** `_assume_role()` calls `sts:AssumeRole` with the role ARN and a fixed session name.
- **Caching and refreshing.** `_get_session()` builds an aioboto3 session from the temporary credentials and keeps it.
  It assumes the role again when there are less than 5 minutes left before the credentials expire (they last about an hour). The refresh runs under an `asyncio.Lock`, so two requests at once do not both refresh.
- **Query results location.** The AP role can only write Athena results to its own folder in the query results bucket. The app builds it as `ATHENA_OUTPUT_BASE` + the assumed role's user ID + `/`.
  The user ID comes from `AssumedRoleUser.AssumedRoleId` in the `AssumeRole` response. The fixed session name keeps it the same after each refresh.
- **Region.** The Athena client uses `athena_client_region`, which is `ATHENA_REGION` if set, otherwise `aws_region`. AP's data is in `eu-west-1`.
- **Logging.** Each time the role is assumed, the app logs the role ARN, session name and expiry at INFO level. Credentials are never logged.
- **Errors.** AWS errors (including a failed assume-role call) return a 502. A failed Athena query returns a 500.

## Local development

Locally, leave `ATHENA_ROLE_ARN` unset. The app then uses your SSO profile and the COAT development account.
Your own identity is not trusted by the AP role, so the AP path cannot be run locally. It is covered by unit tests and tested in Cloud Platform.

The copy of `fct_daily_cost` in the COAT development account is not reliable for checking figures. It contains duplicated rows and is an older version of the model.
Check figures against AP.

## Testing

### Unit tests

`tests/v1/services/test_athena.py` covers the AP path with a mocked STS client: assuming the role, building the results location, caching, refreshing near expiry, the missing `ATHENA_OUTPUT_BASE` error, and logging without credentials.

```bash
uv run pytest
```

### In Cloud Platform

Replace `<env>` with `dev` or `prod`.

Check the settings reached the pod:

```bash
kubectl exec -n coat-cost-api-<env> deploy/coat-cost-api -- env | grep ATHENA_
```

Get an API key (currently stored in a Kubernetes Secret) and port-forward:

```bash
kubectl get secrets -n coat-cost-api-<env>
export API_KEY=$(kubectl get secret coat-cost-api -n coat-cost-api-<env> -o jsonpath='{.data.API_KEY}' | base64 --decode)
kubectl port-forward -n coat-cost-api-<env> svc/coat-cost-api 8080:80
```

Call `/daily` in another terminal:

```bash
curl -s "http://localhost:8080/api/v1/cloud-cost/daily?start_usage_date=2025-11-01&end_usage_date=2025-11-03&region=eu-west-2&limit=5" \
  -H "Authorization: Bearer $API_KEY"
```

Check the role was assumed. After the first query there should be one line per refresh, not one per request:

```bash
kubectl logs -n coat-cost-api-<env> deploy/coat-cost-api | grep "Assumed AP role"
```

### Checking each permission from a pod

These scripts are useful when setting up a new environment or debugging `AccessDenied`. They read the role ARN from the pod's own environment.

Test script: assume the role (tests the Cloud Platform policy and the AP trust):

```bash
kubectl exec -i -n coat-cost-api-<env> deploy/coat-cost-api -- python - <<'PY'
import os
import boto3

sts = boto3.client("sts", region_name="eu-west-2")
print("Me now:", sts.get_caller_identity()["Arn"])
resp = sts.assume_role(RoleArn=os.environ["ATHENA_ROLE_ARN"], RoleSessionName="coat-cost-api")
print("Assumed:", resp["AssumedRoleUser"]["Arn"])
print("Expires:", resp["Credentials"]["Expiration"])
PY
```

Test script: run a query as the role (tests the Data Engineering access):

```bash
kubectl exec -i -n coat-cost-api-<env> deploy/coat-cost-api -- python - <<'PY'
import os
import time
import boto3

resp = boto3.client("sts", region_name="eu-west-2").assume_role(
    RoleArn=os.environ["ATHENA_ROLE_ARN"], RoleSessionName="coat-cost-api"
)
creds = resp["Credentials"]
session = boto3.Session(
    aws_access_key_id=creds["AccessKeyId"],
    aws_secret_access_key=creds["SecretAccessKey"],
    aws_session_token=creds["SessionToken"],
)
athena = session.client("athena", region_name=os.environ["ATHENA_REGION"])
query_id = athena.start_query_execution(
    QueryString="SELECT COUNT(*) FROM fct_daily_cost",
    QueryExecutionContext={"Database": os.environ["ATHENA_DATABASE"]},
    ResultConfiguration={
        "OutputLocation": f"{os.environ['ATHENA_OUTPUT_BASE']}{resp['AssumedRoleUser']['AssumedRoleId']}/"
    },
    WorkGroup="primary",
)["QueryExecutionId"]

while True:
    status = athena.get_query_execution(QueryExecutionId=query_id)["QueryExecution"]["Status"]
    if status["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
        break
    time.sleep(2)

print("State:", status["State"], status.get("StateChangeReason", ""))
if status["State"] == "SUCCEEDED":
    print(athena.get_query_results(QueryExecutionId=query_id)["ResultSet"]["Rows"])
PY
```

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `/daily` returns 502 with `AccessDenied` on `sts:AssumeRole`, saying the role is not authorized | The Cloud Platform policy is missing, not applied, or has the wrong role name | Check `iam.tf` in the namespace and that the change has been applied |
| `/daily` returns 502 with `AccessDenied` on `sts:AssumeRole`, and `iam.tf` is correct | The AP role does not trust this environment's IRSA role | Check "Access via Cloud Platform" in Control Panel for this environment's ARN, with no spaces or line breaks |
| `/daily` returns 502 with `AccessDenied` on `athena:StartQueryExecution` | The role has no access to the database | Check the entry in `db_app_policies.py` |
| `/daily` returns 500 and the query failed writing results | The results location is wrong | Check `ATHENA_OUTPUT_BASE` |
| Database or table not found | Wrong region or database | Check `ATHENA_REGION` and `ATHENA_DATABASE` |
| `/daily` returns 500 with "ATHENA_OUTPUT_BASE must be set" | The role ARN is set without the output base | Set `ATHENA_OUTPUT_BASE` in the Helm values |
| No "Assumed AP role" log line | No query has run since the pod started, or the role ARN is not set | Call `/daily` once, then check the env vars |

## Maintenance

- **IRSA role changes:** the IRSA role names have a generated suffix. If the IRSA module in a namespace is recreated, its ARN changes.
  Update "Access via Cloud Platform" in Control Panel with the new ARN, or the assume-role call fails.
- **More databases:** add them to the `alpha_app_coat-cost-api` entry in `db_app_policies.py` with a PR to `data-engineering-database-access`.
- **A new environment:** add its IRSA role ARN in Control Panel, add the assume-role policy to its namespace, and set the AP values in its Helm values.
- **Rolling back:** redeploy the previous release. Before `v0.2.0`, API on Cloud Platform did not have data access.

## References

- [ADR 01 - Integration of web applications with data in AP](https://cloud-optimisation-and-accountability.justice.gov.uk/documentation/team-information/internal-processes/webapp-ap-integration.html)
- [AP user guidance: webapps](https://user-guidance.analytical-platform.service.justice.gov.uk/apps/static-app.html)
- [Cloud Platform: accessing AWS resources in other accounts](https://user-guide.cloud-platform.service.justice.gov.uk/documentation/other-topics/access-cross-aws-resources-irsa-eks.html)
- [data-engineering-database-access](https://github.com/moj-analytical-services/data-engineering-database-access)
- AP registration: [data-platform-support#1750](https://github.com/ministryofjustice/data-platform-support/issues/1750)
- Ticket: [cloud-optimisation-and-accountability#1069](https://github.com/ministryofjustice/cloud-optimisation-and-accountability/issues/1069)