# COAT COST API - POC

[![MOJ Repository Compliance Badge](https://github-community.service.justice.gov.uk/repository-standards/api/coat-cost-api/badge)](https://github-community.service.justice.gov.uk/repository-standards/technical-standard/repositories/coat-cost-api)

Proof of Concept API for retrieving cloud cost data.

## Prerequisites (for dev)

- [uv](https://docs.astral.sh/uv/) for dependency management
- Docker, to run this in a container
- AWS SSO access to the `modernisation-platform-developer` profile, with
  permissions to query Athena in `coat-development`
- A `.env` file in the repo root (copy `.env.example`). Set `API_KEY` to a random value of at least 32 characters, e.g.:

  ```bash
  python3 -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

## Running locally

### Option 1: plain uv

Make sure you have an active AWS SSO session first:

```bash
aws sso login --profile modernisation-platform-developer
export AWS_PROFILE=modernisation-platform-developer
```

Then install dependencies and run the app:

```bash
uv sync
uv run fastapi dev app/main.py
```

The API will be available at `http://localhost:8000`. Swagger/API docs are at
`http://localhost:8000/docs`.

### Option 2: Docker, via Makefile

```bash
make run
```

This builds the image and starts the container, mounting your `~/.aws`
folder into the container so it can use your existing SSO session. The API
will be available at `http://localhost:8000`.

Other Makefile targets:

```bash
make build   # build the image only
make stop    # stop the running container
make shell   # open a shell inside the running container
make health  # curl the /health endpoint
```

---

## curl commands to test /daily endpoints: 

`/daily` needs the API key from your `.env`:

```bash
export API_KEY=<the value of API_KEY in your .env>
```

### Health check - no AWS dependency
```
curl "http://localhost:8000/health"
```

### Single dimension filter - returns real data
```
curl -H "Authorization: Bearer $API_KEY" "http://localhost:8000/api/v1/cloud-cost/daily?start_usage_date=2025-12-01&end_usage_date=2025-12-10&business_unit=HMPPS"
```

### Multiple dimensions at once
```
curl -H "Authorization: Bearer $API_KEY" "http://localhost:8000/api/v1/cloud-cost/daily?start_usage_date=2025-12-01&end_usage_date=2025-12-10&business_unit=LAA&region=eu-west-2"
```

### Missing required categorical param - expect a clean 422
```
curl -H "Authorization: Bearer $API_KEY" "http://localhost:8000/api/v1/cloud-cost/daily?start_usage_date=2025-12-01&end_usage_date=2025-12-10"
```

### Missing required date params entirely - expect a 422
```
curl -H "Authorization: Bearer $API_KEY" "http://localhost:8000/api/v1/cloud-cost/daily?business_unit=HMPPS"
```

### Returns an empty result - handled gracefully
```
curl -H "Authorization: Bearer $API_KEY" "http://localhost:8000/api/v1/cloud-cost/daily?start_usage_date=2025-12-01&end_usage_date=2025-12-10&business_unit=NOT_A_REAL_UNIT"
```

#### Concurrency check
```
time (
  curl -s -o /dev/null -w "req1: %{http_code} in %{time_total}s\n" -H "Authorization: Bearer $API_KEY" "http://localhost:8000/api/v1/cloud-cost/daily?start_usage_date=2025-01-01&end_usage_date=2025-12-24&business_unit=HMPPS" &
  curl -s -o /dev/null -w "req2: %{http_code} in %{time_total}s\n" -H "Authorization: Bearer $API_KEY" "http://localhost:8000/api/v1/cloud-cost/daily?start_usage_date=2025-01-01&end_usage_date=2025-12-24&business_unit=LAA" &
  wait
)
```


## Linting & type checking

This repo uses `ruff` for linting/import sorting and `mypy` for static type
checking, both configured in `pyproject.toml`.

```bash
uv run ruff check app/          # lint
uv run ruff format app/         # auto-format
uv run mypy app/                # type check
uv run pytest -q                # tests
```

## Project structure

```
app/
├── main.py              — creates the app, registers exception handlers, defines /health
├── api/v1/
│   ├── router.py        — collects all v1 endpoint routers
│   └── endpoints/
│       └── daily.py     — GET /api/v1/cloud-cost/daily
├── core/
│   ├── auth.py          — API key check
│   └── config.py        — env-driven settings
├── schemas/
│   └── daily.py         — request/response shapes for /daily
└── services/
    ├── athena.py        — AthenaService, aioboto3 calls
    └── query_builder/   — SQL builders, by domain
tests/                   — test suite, mirrors app/
docs/                    — design and how-to docs
```

## Snyk alerts

The Snyk workflow scans the container image and the source on pull requests, pushes to `main`, every Monday at 00:00 UTC, and when someone runs it manually. A job fails when it finds a high or critical issue. The container job fails only when that issue can be upgraded.

A failed Snyk Container or Snyk Code job still fails a pull request, but it posts to #coat-notifications only for a push to `main` or the Monday run. The Slack workflow uses two variables:

| Variable | Value |
| --- | --- |
| `repository` | `ministryofjustice/coat-cost-api` |
| `run_id` | Link to the Actions run, used by **Open Github Action** |

The trigger URL is the `COAT_NOTIFICATIONS_SLACK_WEBHOOK` repository secret.

## Documentation

- [API Authentication approach](docs/api-authentication.md)
- [How to create Cloud Platform Namespaces](docs/create-cloud-platform-namespace.md)
- [How to deploy to the Cloud Platform](docs/deploying-to-cloud-platform.md)
- [Analytical Platform integration](docs/analytical-platform-integration.md)
