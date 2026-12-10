# CivicPulse — Data Foundation and Service Analytics

## Overview

CivicPulse is a service analytics platform designed to
turn reliable, validated data into meaningful insights,
monitor service performance, and support operational
dashboards and reproducible regulatory reporting.

## Project Information

- Client: Kshipra Jal Seva Limited (Simulated)
- Phase: 1 — Data Foundation and Service Analytics
- Target Release: v1.0.0

## Objectives

- Reliable and idempotent monthly data ingestion.
- Auditable data validation and rejection handling.
- Structured analytical tables using DuckDB and Parquet.
- Complaint-level and incident-level service analytics.
- Centralised service performance metrics.
- Interactive operational dashboards.
- Reproducible monthly regulatory reporting.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.12 | Core development |
| DuckDB | Analytical database |
| Parquet | Columnar data storage |
| Polars / pandas | Data processing |
| Pandera | Data validation |
| Streamlit | Dashboard development |
| Pytest | Automated testing |
| Docker | Containerisation |
| GitHub Actions | Continuous integration |

## Repository Structure

```text
civicpulse-analytics/
├── .github/workflows/  # CI configuration
├── pipeline/           # Ingestion and validation
├── sql/                # Warehouse tables and SQL
├── metrics/            # Centralised business metrics
├── notebooks/          # Exploratory analysis
├── dashboard/          # Streamlit application
├── tests/              # Automated tests
├── data/               # Local data (not tracked)
│   ├── raw/
│   └── clean/
├── Dockerfile
├── Makefile
├── requirements.txt
└── README.md
```

## Prerequisites

- Python 3.11+ (recommended: Python 3.12)
- Git
- Docker
- GNU Make (optional)

## Local Setup

Clone the repository and navigate to the project folder.

Create a Python virtual environment:

```cmd
py -3.12 -m venv .venv
```

Activate the environment on Windows CMD:

```cmd
.venv\Scripts\activate.bat
```

Install dependencies:

```cmd
python -m pip install -r requirements.txt
```

Verify the environment:

```cmd
python --version
python -m pip check
```

## Pipeline Execution

```cmd
python -m pipeline
```

Alternatively, using Make:

```bash
make run
```

## Docker Execution

Build the image:

```cmd
docker build -t civicpulse-analytics:0.1.0 .
```

Run the container:

```cmd
docker run --rm civicpulse-analytics:0.1.0
```

## Testing

```cmd
python -m pytest tests/ -v
```

## Development Workflow

1. Create a branch for each assigned task.
2. Make small commits with descriptive messages.
3. Push changes to the task branch.
4. Open a pull request against main.
5. Obtain a teammate's review before merging.

Do not commit directly to main.

## Data Privacy

Client data, credentials and personal information
must not be committed to the repository.

Raw and processed datasets are stored locally
in the data directory, outside version control.

Notebook outputs must be cleared before committing.

## Project Status

Phase 1 — Initial infrastructure setup.

The current pipeline is an executable stub.
Data ingestion, validation, analytical modelling,
metrics and dashboard functionality will be
implemented in subsequent tasks.