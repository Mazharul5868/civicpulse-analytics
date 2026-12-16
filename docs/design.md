# CivicPulse — Technical Data Design

**Classification:** Confidential — authorised project team only  
**Release:** 1.0.0 | **Design version:** 0.3.0 | **Status:** Draft for approval  
**Client:** Kshipra Jal Seva Limited (simulated)  
**Design owner:** Mazharul Aslam Talukder

## 1. Purpose and scope

CivicPulse is intended to help the client understand how well its service teams respond to complaints. The main question for this release is which zones miss their leak repair targets most often, and whether performance has improved over the twelve months. To answer that question reliably, we first need a consistent way to load, check and organise the complaint register. The same data and calculations will support the dashboard, weekly operations report and monthly regulatory return.

The design is based on the BRD (LV/DEL/BRD/2026-121 v1.0), both reporting templates and the supplied complaint register and SLA targets screenshots. The BRD describes 31,845 records across November 2025 to October 2026. The twelve CSV exports and the full targets file have not yet been profiled; the holiday calendar and client clarification responses have not been supplied. As a result, this is a design proposal, not an approved schema. Forecasting, network modelling and changes to the existing complaint register are outside this release.

## 2. Architecture and storage

```mermaid
flowchart TD
 A[Restricted immutable raw files] --> B[Loader and schema checks]
 B --> C[Row validation and approved corrections]
 C --> D[Sanitised rejects and row audit]
 C --> E[Versioned clean Parquet]
 E --> F[DuckDB facts and dimensions]
 F --> G[Central SQL measures and daily views]
 G --> H[Authenticated Streamlit dashboard]
 G --> I[Weekly and management reports]
 G --> J[Approved immutable monthly snapshots]
 B --> K[Run log and manifest]
```

The project will use Python 3.12, Polars for processing, Pandera for validation, DuckDB over Parquet for analytics, and Streamlit for the dashboard. Docker and GitHub Actions will help the team run and test the project consistently.

We will keep the original files in `data/raw/` and write validated, privacy-safe Parquet files to `data/clean/`. The original files are our evidence when a figure is questioned, so the pipeline must never overwrite them. The database metadata and approved regulatory returns also need restricted, persistent storage outside Git.

Implementation responsibilities:

| Location | Responsibility |
|---|---|
| `pipeline/ingest.py` | Read files and manage load history. |
| `pipeline/validate.py` | Check rows and apply approved corrections. |
| `sql/` | Build analytical tables and views. |
| `metrics/` | Define calculations shared by the dashboard and reports. |
| `dashboard/` | Present approved analytical data through Streamlit. |
| `docs/decisions.md` | Record decisions, their reasons and approval. |
| `tests/` | Verify validation rules, measures and acceptance criteria. |

Publication and recovery follow the single-writer process in Section 6.

## 3. Source contract and mapping

Before designing the warehouse, we need to understand what each source field represents. The following mapping is based on BRD section 8 and the screenshot. The screenshots establish visible headers and examples, not full-file data types or value domains.

| Source | Proposed handling |
|---|---|
| COMP_NO | Read as text; validate nonblank; derive a stable internal complaint key; confirm identifier syntax and conflicts. |
| REG_DT | Parse only approved unambiguous formats; retain original registration time on reopening; derive registration month. |
| CLOSE_DT | Nullable timestamp; validate chronological consistency. |
| COMP_TYPE | Map using approved category aliases; identify BILLING and TEST separately. |
| ZONE | Map approved aliases to 12 zones; blank becomes Unallocated with audit code. Unknown nonblank zone requires validation. |
| STATUS | Apply approved case/whitespace mapping; validate against agreed status and timestamp rules. |
| SOURCE | Map approved channels; retain channel information in row lineage, never count channels as complaints. |
| CONSUMER | Personal data: do not project, persist, log or display outside restricted raw files. |
| MOBILE | Personal data: same exclusion; never infer missing zones from phone numbers. |
| LOCALITY | Free text: use approved locality dictionary and internal key; never persist unscreened strings outside raw. |
| RESOLVED_DT | Optional column before April 2026; nullable afterwards subject to approved status rules; do not invent historical values. |

The targets screenshot contains three fields: `COMP_TYPE` (category), `TIME_ALLOWED_HRS` (positive hours) and `CLOCK` (`WORKING` or `24X7`). The observed values are:

| Category | Allowed hours | Clock in targets file |
|---|---:|---|
| Leakage | 24 | WORKING |
| No Water | 12 | 24X7 |
| Low Pressure | 48 | WORKING |
| Sewer Overflow | 8 | 24X7 |
| Contaminated Water | 24 | 24X7 |
| Meter Fault | 72 | WORKING |

R19 conflicts with the targets file for contaminated water. Neither clock will be assumed authoritative until the client confirms it. The screenshot has no effective dates; historical applicability must be agreed. Load targets from the approved file rather than hardcoding these values.

The complaint screenshot shows `ZONE 7A`, `IN PROGRESS`, `NO WATER SUPPLY`, `No supply`, `Chamber overflow`, mixed timestamp formats, resolution before registration and valid cross-month closures. Confirm the zone and category aliases, status rules and timestamp formats before loading. A closure in a later month is not itself an error. The September export also needs clarification before it is loaded. We should not guess the correct date format or shift timestamps to make them fit a month.

We propose using Asia/Kolkata as the business timezone, subject to confirmation. Store timezone-aware timestamps and use the local calendar for daily and monthly reporting. Accept only agreed, unambiguous date formats.

## 4. Tables

The proposed model uses 15 DuckDB objects: nine stored tables and six views (including the view over clean Parquet). Each definition states the purpose, key and source of its columns. Raw source values remain in restricted files; the raw metadata and row audit provide traceability without copying personal information.

- Raw: `raw_files` and the row index in `row_audit`.
- Rejects: `rejects` (view over `row_audit`).
- Run log: `run_log`.
- Dimensions: `dim_date`, `dim_zone`, `dim_category`, `dim_sla_rule`, `dim_work_interval`.
- Facts: `fact_complaint_version`, `fact_complaint`, `fact_incident`.
- Daily: `daily_service`.
- Regulatory: `return_manifest`, `monthly_return`.

Columns are required unless marked nullable. Keys and foreign keys (FK) are enforced for stored tables where supported; test uniqueness and references for views. All counts must be nonnegative. Store approved alias dictionaries, calendar inputs and versioned rules in restricted configuration; they are not additional DuckDB tables. Use stable keys and test consistency across loads.

### `raw_files`

**Purpose:** Stores one record per immutable source file version for traceability and duplicate detection.

**Storage:** Table. **Key:** file_id. Do not store arbitrary paths or personal values. Retain superseded input versions.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| file_id | VARCHAR | Generated from file kind, source month and SHA-256 |
| file_kind | VARCHAR | Input classification: complaints, targets or holidays |
| source_month | DATE (nullable) | Approved export month; null for non-monthly reference files |
| sha256 | VARCHAR | Hash of original file bytes |
| storage_ref | VARCHAR | Safe relative locator within restricted raw storage |
| source_revision | VARCHAR (nullable) | Client-approved revision identifier |

### `run_log`

**Purpose:** Records one ingestion attempt, including its inputs, counts and outcome.

**Storage:** Table. **Key:** run_id. Counts are nonnegative. Corrected is a subset of loaded. A correction means an approved change to a source value, not routine parsing, scope or lineage tagging. The manifest identifies the published generation.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| run_id | UUID | Generated at start |
| file_id | VARCHAR (nullable) | FK to raw_files; null if identity unavailable |
| started_at | TIMESTAMPTZ | System clock |
| finished_at | TIMESTAMPTZ (nullable) | System clock on completion |
| duration_ms | BIGINT (nullable) | Elapsed execution time |
| rows_read | BIGINT | Count of source records processed |
| rows_loaded | BIGINT | Accepted source records |
| rows_set_aside | BIGINT | Distinct rejected/excluded source records |
| rows_corrected | BIGINT | Accepted records with at least one approved value correction |
| status | VARCHAR | STARTED, SUCCEEDED, SKIPPED_IDENTICAL or FAILED |
| error_code | VARCHAR (nullable) | Safe run error code |
| input_manifest | JSON | Exact file IDs/hashes, revision precedence and reference versions |
| rules_version | VARCHAR | Approved rules/configuration version |
| code_version | VARCHAR | Git commit SHA |

### `row_audit`

**Purpose:** Records one outcome per source row per run, including approved corrections and lineage.

**Storage:** Table. **Key:** (run_id, file_id, row_number). No raw values. Run log provides rule version and timestamp. This table also serves as the raw row index.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| run_id | UUID | FK to run_log |
| file_id | VARCHAR | FK to raw_files |
| row_number | BIGINT | Logical CSV record position, excluding header; stable across replay |
| complaint_key | VARCHAR (nullable) | Internal identifier derived from COMP_NO when valid |
| disposition | VARCHAR | LOADED or SET_ASIDE |
| reason_codes | VARCHAR[] | Set-aside codes; empty for loaded rows |
| correction_codes | VARCHAR[] | Approved correction, scope and lineage codes |
| changed_fields | VARCHAR[] | Names of changed source fields only |

### `rejects`

**Purpose:** Lists one record per set-aside source row for investigation and quality reporting.

**Storage:** View. **Key:** (run_id, file_id, row_number). Filter row_audit to SET_ASIDE for completed successful runs. No duplicate rejection storage.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| run_id | UUID | row_audit.run_id |
| file_id | VARCHAR | row_audit.file_id |
| row_number | BIGINT | row_audit.row_number |
| reason_codes | VARCHAR[] | row_audit.reason_codes |
| rejected_at | TIMESTAMPTZ | Completed run timestamp |

### `dim_date`

**Purpose:** Provides one record per local calendar date for reporting and working-time calculations.

**Storage:** View. **Key:** date_key. Use the approved calendar version recorded in the manifest; extend coverage as needed.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| date_key | DATE | Generated calendar covering inputs, reporting and deadlines |
| year | SMALLINT | Calendar year |
| month | SMALLINT | Calendar month |
| month_start | DATE | First day of month |
| weekday | SMALLINT | ISO weekday (Monday=1) |
| is_public_holiday | BOOLEAN (nullable) | Approved holiday calendar; unknown is null |

### `dim_zone`

**Purpose:** Stores one record per approved zone, including Unallocated.

**Storage:** Table. **Key:** zone_key. Use unique zone names; do not map Zone 7A without approval.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| zone_key | SMALLINT | Assigned stable internal key |
| zone_name | VARCHAR | Approved canonical label |
| is_unallocated | BOOLEAN | True for Unallocated |

### `dim_category`

**Purpose:** Stores one record per approved complaint category and its analytical scope.

**Storage:** Table. **Key:** category_key. TEST is excluded before fact creation.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| category_key | VARCHAR | Assigned stable category identifier |
| category_name | VARCHAR | Approved canonical category label |
| in_scope | BOOLEAN | Approved scope; false for billing |
| is_leak | BOOLEAN (nullable) | Approved leak classification |

### `dim_sla_rule`

**Purpose:** Stores one record per approved category target and effective period.

**Storage:** Table. **Key:** sla_rule_id. Positive target; no overlapping effective periods within a rule version. Unconfirmed targets remain unavailable for SLA calculation.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| sla_rule_id | VARCHAR | Generated stable rule identifier |
| category_key | VARCHAR | FK to dim_category |
| allowed_minutes | INTEGER | TIME_ALLOWED_HRS multiplied by 60 |
| clock_type | VARCHAR | Approved CLOCK mapping to WORKING or CONTINUOUS |
| effective_from | DATE | Client-approved start date |
| effective_to | DATE (nullable) | Client-approved exclusive end date |
| source_file_id | VARCHAR | FK to raw_files (targets) |
| rule_version | VARCHAR | Approved rule/configuration version |

### `dim_work_interval`

**Purpose:** Provides one record per working interval for SLA calculation.

**Storage:** View. **Key:** interval_start. Monday–Saturday excluding approved holidays; do not infer unknown holiday dates as working days.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| date_key | DATE | FK to dim_date |
| interval_start | TIMESTAMPTZ | Local 10:00 on approved working date |
| interval_end | TIMESTAMPTZ | Local 17:30 on approved working date |

### `fact_complaint_version`

**Purpose:** Provides one record per accepted source row, preserving legitimate updates and channel lineage.

**Storage:** View over versioned clean Parquet. **Key:** (file_id, row_number) within published generation. Version precedence comes from the approved input manifest; preserve accepted rows in immutable generations.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| file_id | VARCHAR | FK to raw_files |
| row_number | BIGINT | CSV record position |
| complaint_key | VARCHAR | Stable keyed pseudonym from COMP_NO |
| registered_at | TIMESTAMPTZ | Parsed REG_DT |
| closed_at | TIMESTAMPTZ (nullable) | Parsed CLOSE_DT |
| resolved_at | TIMESTAMPTZ (nullable) | Parsed RESOLVED_DT |
| category_key | VARCHAR | COMP_TYPE mapping; FK to dim_category |
| zone_key | SMALLINT | ZONE mapping; FK to dim_zone |
| locality_key | VARCHAR (nullable) | Approved zone/locality mapping; no free text |
| status | VARCHAR | Approved STATUS mapping |
| source_channel | VARCHAR (nullable) | Approved SOURCE mapping |
| rules_version | VARCHAR | Approved validation/mapping version |

### `fact_complaint`

**Purpose:** Provides one canonical record per unique complaint for performance analysis.

**Storage:** View. **Key:** complaint_key. Select canonical version deterministically; join dim_category to determine analytical scope. Compute group membership in the complaint view using shared SQL; the incident view aggregates that view, never the reverse.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| complaint_key | VARCHAR | Selected fact_complaint_version key |
| file_id | VARCHAR | Selected source version file ID |
| row_number | BIGINT | Selected source version row number |
| registered_at | TIMESTAMPTZ | Original registration retained across approved versions |
| registration_date | DATE | Local date of registered_at |
| closed_at | TIMESTAMPTZ (nullable) | Selected version |
| resolved_at | TIMESTAMPTZ (nullable) | Selected version |
| end_at | TIMESTAMPTZ (nullable) | Approved resolution endpoint |
| category_key | VARCHAR | Selected version; FK to dim_category |
| zone_key | SMALLINT | Selected version; FK to dim_zone |
| locality_key | VARCHAR (nullable) | Selected version |
| status | VARCHAR | Selected version |
| incident_key | VARCHAR (nullable) | Deterministic incident grouping; logical reference to fact_incident |
| sla_rule_id | VARCHAR (nullable) | Applicable approved target at registration |
| due_at | TIMESTAMPTZ (nullable) | Registration plus allowed clock time |
| elapsed_minutes | DOUBLE (nullable) | Actual minutes between start and approved end |
| sla_counted_minutes | DOUBLE (nullable) | Minutes counted under approved clock |
| sla_met | BOOLEAN (nullable) | Exact end time compared with deadline |
| metric_flags | VARCHAR[] | Known limitations affecting measures |

### `fact_incident`

**Purpose:** Provides one record per derived incident to distinguish service events from complaints.

**Storage:** View. **Key:** incident_key. Aggregate only eligible in-scope complaints with known membership; disclose ungrouped counts. Do not treat missing evidence as a resolved incident.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| incident_key | VARCHAR | Deterministic identifier from approved grouping |
| category_key | VARCHAR | Member complaint category |
| zone_key | SMALLINT | Member complaint zone |
| locality_key | VARCHAR (nullable) | Member complaint locality |
| opened_at | TIMESTAMPTZ | Earliest member registration |
| opened_date | DATE | Local date of opened_at |
| end_at | TIMESTAMPTZ (nullable) | Approved incident endpoint |
| complaint_count | BIGINT | Count of distinct member complaints |
| sla_rule_id | VARCHAR (nullable) | Approved incident target at start |
| due_at | TIMESTAMPTZ (nullable) | Approved incident deadline |
| elapsed_minutes | DOUBLE (nullable) | Actual elapsed duration |
| sla_counted_minutes | DOUBLE (nullable) | Approved clock duration |
| sla_met | BOOLEAN (nullable) | Exact endpoint compared with deadline |
| metric_flags | VARCHAR[] | Grouping, history or SLA limitations |

### `daily_service`

**Purpose:** Stores one daily summary per date, zone, category and entity level for dashboard trends.

**Storage:** Table (rebuilt from central SQL). **Key:** (date_key, zone_key, category_key, entity_level). Unknown aggregates are null, not zero. Compute median/P90 and backlog-age breakdown from shared SQL on entity-level evidence, not a separate stored daily table.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| date_key | DATE | FK to dim_date |
| zone_key | SMALLINT | FK to dim_zone |
| category_key | VARCHAR | FK to dim_category |
| entity_level | VARCHAR | COMPLAINT or INCIDENT |
| opened_count | BIGINT | Starts on local date |
| resolved_count | BIGINT (nullable) | Approved resolution events on date |
| open_start_count | BIGINT (nullable) | Open at start of date |
| open_end_count | BIGINT (nullable) | Open at end of date |
| overdue_end_count | BIGINT (nullable) | Open beyond deadline at end of date |
| resolved_within_count | BIGINT (nullable) | Resolved within target on date |
| resolved_late_count | BIGINT (nullable) | Resolved late on date |
| resolved_sla_unknown_count | BIGINT (nullable) | Resolved but SLA outcome unknown |
| overdue_unknown_count | BIGINT (nullable) | Open but deadline unknown |
| history_complete | BOOLEAN | Whether historical states are supported |

### `return_manifest`

**Purpose:** Stores one record per approved monthly return and its reproducibility evidence.

**Storage:** Table. **Key:** return_id; unique report_month. Insert once; never update or delete through ordinary loads or rebuilds.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| return_id | UUID | Generated on approval |
| report_month | DATE | Registration cohort month |
| cutoff_at | TIMESTAMPTZ | Approved reporting cutoff |
| approved_at | TIMESTAMPTZ | Actual approval time |
| approval_ref | VARCHAR | Safe approval reference |
| input_manifest | JSON | Frozen input versions, precedence, rules and calendar |
| code_version | VARCHAR | Git commit used |
| output_sha256 | VARCHAR | Hash of canonical ordered return rows |

### `monthly_return`

**Purpose:** Stores one record per category per approved monthly return, including the exact filed figures.

**Storage:** Table. **Key:** (return_id, category_key). Freeze labels and figures. No live category lookup required to reproduce the filed report.

| Column | DuckDB type | Source or derivation |
|---|---|---|
| return_id | UUID | FK to return_manifest |
| category_key | VARCHAR | Category identifier at approval |
| category_label | VARCHAR | Frozen approved label |
| registered_count | BIGINT | Registration cohort count |
| within_time_count | BIGINT | Resolved within target by cutoff |
| late_count | BIGINT | Resolved late by cutoff |
| pending_count | BIGINT | Pending at cutoff |
| pct_display | INTEGER (nullable) | Approved whole-number percentage |

### Relationships

Each accepted record references its source file and row position. Canonical complaints select one approved version, join zone/category/SLA reference data, and receive at most one incident key. Incident facts aggregate those memberships. Daily summaries and reports reuse the same measures. Section 6 defines version selection and publication; Section 7 defines grouping and SLA logic.

## 5. Row validation and reason codes

Check every row against the approved schema and business rules. Apply only approved mappings; retain all applicable codes and count each set-aside row once. File-level failures stop publication. The catalogue remains subject to profiling and client agreement.

### 5.1 Set-aside codes

| Code | One-line meaning |
|---|---|
| `ROW_STRUCTURE_INVALID` | Row cannot be interpreted according to the approved source schema. |
| `COMPLAINT_ID_MISSING` | Complaint reference is absent. |
| `COMPLAINT_ID_INVALID` | Reference violates the approved identifier contract, if one is confirmed. |
| `REG_DT_MISSING` | Registration timestamp is absent. |
| `REG_DT_INVALID` | Registration timestamp cannot be parsed unambiguously using approved formats. |
| `CLOSE_DT_INVALID` | Nonblank closure timestamp cannot be parsed unambiguously. |
| `RESOLVED_DT_INVALID` | Nonblank resolution timestamp cannot be parsed unambiguously. |
| `CLOSE_BEFORE_REG` | Closure precedes original registration. |
| `RESOLVED_BEFORE_REG` | Resolution precedes original registration. |
| `CATEGORY_MISSING` | Complaint type is absent. |
| `CATEGORY_UNKNOWN` | Complaint type cannot be mapped to an approved category. |
| `ZONE_UNKNOWN` | Nonblank zone cannot be mapped to an approved zone. |
| `STATUS_MISSING` | Status is absent. |
| `STATUS_UNKNOWN` | Status cannot be mapped to an approved value. |
| `STATUS_TIMESTAMP_CONFLICT` | Status and timestamps violate an approved consistency rule. |
| `DUPLICATE_EXACT` | Redundant source row represents an already accounted-for identical complaint version. |
| `COMPLAINT_VERSION_CONFLICT` | Competing versions cannot be resolved using approved precedence. |
| `TEST_RECORD` | Source record is marked TEST and is not a complaint. |
| `REPORTING_PERIOD_INVALID` | Registration or source period violates an approved export contract. |
| `SOURCE_UNKNOWN` | Source channel violates the approved domain if channel validation is required. |

Do not reject blank zones or absent pre-April RESOLVED_DT. Do not use an unconfirmed ID regex or reporting-month mismatch rule. Missing SLA rule/holiday evidence is a reference-data issue, not necessarily an invalid complaint; retain valid complaint and mark metric unavailable; block affected regulatory finalisation until resolved. Unknown locality must not cause all missing localities to be merged into a single incident; retain otherwise valid complaints with a null locality and flag incident grouping uncertainty, subject to approval. Non-consumer zoning and tanker requests remain open.

### 5.2 Loaded-with-correction and scope codes

| Code | One-line meaning |
|---|---|
| `DATE_FORMAT_NORMALISED` | An approved unambiguous source timestamp format was parsed to the canonical type. |
| `CATEGORY_ALIAS_MAPPED` | An approved category spelling or abbreviation was mapped. |
| `ZONE_ALIAS_MAPPED` | An approved zone alias was mapped. |
| `ZONE_UNALLOCATED` | Missing zone was assigned the required Unallocated member. |
| `STATUS_NORMALISED` | Approved status case or whitespace was normalised. |
| `SOURCE_ALIAS_MAPPED` | Approved channel alias was mapped. |
| `LOCALITY_UNMAPPED` | Locality omitted from downstream data because no safe approved mapping exists; incident grouping is uncertain. |
| `LOCALITY_ALIAS_MAPPED` | Approved locality alias was mapped to a safe key. |
| `BILLING_OUT_OF_SCOPE` | Valid billing complaint is retained for reconciliation but excluded from all measures. |
| `CROSS_CHANNEL_LINKED` | Accepted source version is linked to an existing complaint instead of creating another fact. |
| `APPROVED_VERSION_UPDATE` | A legitimate source correction or later version is retained under approved precedence. |
| `RESOLVED_FIELD_NOT_AVAILABLE` | Resolution field is unavailable in a historical source schema; no value inferred. |

Correction and scope codes are not reject codes; source rows are never overwritten. No fuzzy matching, guessed date shifts or undocumented replacements. Corrections record rule version, row reference and changed fields only; authorised reviewers can consult the original raw record separately.

### 5.3 Run-level errors and metric eligibility

| Code | Meaning |
|---|---|
| `FILE_SCHEMA_UNSUPPORTED` | Required file headers/schema cannot be interpreted safely. |
| `FILE_UNREADABLE` | File cannot be read completely. |
| `SOURCE_REVISION_UNCONFIRMED` | Competing file revisions lack approved precedence. |
| `SEPTEMBER_REVIEW_REQUIRED` | September anomaly has not been clarified. |
| `REFERENCE_DATA_UNAVAILABLE` | Required approved reference input is unavailable. |
| `RECONCILIATION_FAILED` | Processed-file row totals do not balance. |
| `PUBLICATION_FAILED` | Atomic publication or metadata commit failed. |
| `SLA_RULE_NOT_FOUND` | No applicable approved target exists; SLA outcome is unknown. |
| `SLA_END_UNKNOWN` | Approved resolution endpoint cannot be determined. |
| `WORK_CALENDAR_INCOMPLETE` | Required working calendar or holiday evidence is incomplete. |
| `INCIDENT_GROUP_UNCERTAIN` | Group membership cannot be established using approved rules. |
| `HISTORY_INCOMPLETE` | Historical state or reopening evidence is insufficient for the requested measure. |

Run errors and metric eligibility flags must be kept distinct from row rejects; central SQL derives eligibility from facts and reference data. Do not convert unknown SLA results into late or within-time outcomes. `HISTORY_INCOMPLETE` flags unavailable reopening or historical state evidence.

## 6. Ingestion, deduplication and reproducibility

1. Register each immutable source file by its SHA-256 and approved month/revision. Validate the header and record the attempt. An identical already-published input is logged as SKIPPED_IDENTICAL with zero processed rows; retain the original successful counts (confirm skip accounting with client). A changed rule version requires an explicit rebuild, not a skipped load.
2. Select active file revisions using approved source precedence, never arrival order. Preserve superseded raw inputs. Read and validate every active source row as needed; record one disposition per row. Accepted cross-channel records may share a complaint key; exact redundant rows are set aside. Valid billing rows count as loaded. For each file, rows read = rows loaded + rows set aside; corrected rows are a subset of loaded.
3. Use a stable keyed pseudonym from COMP_NO, with the same authorised key on replay. Select canonical versions using approved revision/event evidence, retaining original registration on reopening. Unresolved conflicts are set aside rather than arbitrarily choosing a winner. Reconstruct historical states only where evidence supports them.
4. Use one writer. Stage a new immutable clean Parquet generation from active inputs, recalculate affected audit dispositions and derived analytics, and test reconciliation and keys. Commit the active manifest, audit outcomes and daily summaries together in DuckDB. The manifest identifies the exact Parquet generation, active input revisions and audit run for each file. If publication fails, retain the previous generation and record failure separately. Readers use a consistent published generation; coordinate connection refresh and writes. Retain previous audit evidence and any generations needed for filed returns.
5. Proposed commands: `python -m pipeline --month YYYY-MM` for one monthly load and `python -m pipeline --rebuild` for a complete replay. Rebuild current analytics without overwriting filed returns. Replay a filed return separately using its frozen inputs, rules, cutoff and code; compare the canonical output hash. If historical as-of evidence is missing, seek approval for simulated reconstruction rather than claiming actual filed figures.

Run counters describe the requested file; if recalculating other active files, record separate per-file run/audit entries linked by the same generation manifest. Never add counts from repeated attempts to the original twelve-file total.

## 7. Incident grouping and resolution targets

A burst main may generate many complaints even though the repair team is dealing with a single incident. R15 groups complaints of the same category, zone and locality within six hours.

We propose sorting the complaints by registration time and starting a six-hour window at the first complaint. A complaint exactly six hours later stays in that group; a later one starts another group. This interpretation needs client approval, particularly whether the window should instead move with each new complaint. Grouping must also work across month boundaries. Missing locality or zone must not cause unrelated complaints to be combined.

The incident starts at its earliest registration. Proposed closure is the latest member resolution, only when every member is known to be resolved (R17 is open). Derive a stable incident key from the approved grouping and deterministic ordering; membership can change with earlier inputs, but filed returns cannot.

The resolution clock begins at registration. No-water and sewer-overflow complaints use a continuous 24-hour clock. R19 assigns other categories working hours (10:00–17:30, Monday to Saturday), excluding public holidays once confirmed. Contaminated Water is disputed because the targets screenshot specifies 24X7; leave that rule unavailable until approved.

For the continuous clock, calculate the difference between the start and end timestamps. For the working-hours clock, add only the time that overlaps working intervals. Use the applicable approved target from the versioned targets file. We propose counting resolution exactly at the deadline as within time, but the boundary and rounding need approval. Store actual elapsed minutes and SLA-counted minutes separately; compare exact timestamps, not rounded minutes. The client must also confirm which clock is used for the median and 90th percentile, and whether RESOLVED_DT or CLOSE_DT stops the clock. Do not automatically substitute one for the other.

## 8. Measures and report contracts

The dashboard and reports should not calculate the same measure independently. We will define each measure once in `metrics/` and reuse it wherever needed. The board needs incident-level figures, while the weekly report and regulator need complaint-level figures. The definitions below are proposed for both levels where applicable. Historical backlog and reopened complaints need particular care because the exports may not contain a complete event history.

| Measure | Definition / intended calculation |
|---|---|
| Registered | Distinct in-scope entity starts in selected period. |
| Resolved | Distinct in-scope entities with approved end event in selected period. |
| Open backlog | Entities open at selected cutoff, using available as-of evidence; end-of-day boundary is next local midnight exclusive. |
| Brought forward | Open at start of week before new events. |
| Beyond time | Open entities past approved due time at cutoff; unknown deadline separately counted. |
| Median / P90 | Continuous percentile of eligible resolved entity durations in hours; compute from facts. |
| Operational SLA share | Proposed within-time resolved / (within-time resolved + late resolved); disclose unknown count and zero denominator as null. Confirm cohort and denominator. |
| Backlog age | Time from original registration/start to as-of cutoff, with age basis and buckets confirmed. |
| Leak target misses | Rank zones by agreed missed-target rate, show counts and denominator, monthly trend and Unallocated separately; confirm leak categories, pending treatment and minimum sample policy. |

Daily backlog counts are point-in-time values, not additive across dates. Compute median and P90 from individual eligible durations for the selected period, not from averages of daily percentiles. Where reopening history or prior-period backlog is unavailable, disclose incomplete coverage and do not imply exact historical balances. A null end timestamp is not sufficient evidence that a complaint is open: use approved status and as-of evidence; otherwise classify as unknown. The same applies to incidents. Generate daily rows for approved date/zone/category combinations, including zero-activity days; use null for unavailable counts.

Weekly report (formats p1): zone, brought forward, registered, resolved, pending, beyond time, remarks; one row per zone, counting complaints, with burst mains in remarks. Week boundary and reopening effects require confirmation. Opening backlog + registrations − resolutions equals closing backlog only when reopening and other adjustments are absent; otherwise reconcile approved adjustments or disclose the limitation.

Monthly return (formats p2): category, registered, within time, late, pending, % within time. Cohort is registration month per BRD rule 1; pending at month end per BRD §9. The example layout appears to use within-time / registered, not within-time / resolved: 871/1204 rounds to 72%, 802/966 to 83%. Confirm denominator, rounding, cutoff and unknown outcomes before approval. Proposed separate regulator metric (not duplicate of operational measure): within_time_count / registered_count; derive the unrounded rate from frozen counts and store the approved whole-percent display. Registered should partition into within-time, late and pending when all outcomes known; if unknown resolved outcomes remain, block filing and disclose quality issue. Filing due 10th following month; do not assume filing date equals observation cutoff. Zone-wise internal report uses same approved rules. Dashboard uses date/category/zone filters, ranked zones, daily and backlog trends; authorised zone engineers see own zone only, overdue list first on mobile. Findings report at most six charts and three recommendations; directly answer client question with limitations.

## 9. Privacy and security controls

- BRD Annexure A.3 and acceptance §12 prohibit names/phone numbers outside raw files, including logs, screenshots, dashboard, reports and repository. Do not attach original spreadsheets or screenshot to PRs or support messages. Validate using allowlisted column projections and synthetic test records. Screen free text (LOCALITY, SOURCE, errors, filenames) for embedded PII; store approved codes rather than unknown values.
- Restrict raw folder to authorised loader/operators, use encrypted storage and secure transfer; do not expose raw DuckDB views to dashboard. DuckDB local file access is not a substitute for application or OS access control. Use authenticated hosting, TLS, server-side zone authorisation, least privilege and read-only analytics connections. No public access to operational data or report snapshots without written approval.
- Store credentials and pseudonym key in approved secrets management, never Git, Docker image, logs or CI artifacts. Exclude data/, database files, generated reports, logs, notebooks with outputs, secrets and raw files from Git/Docker context. Use explicit Docker COPY allowlist where possible, non-root runtime and read-only raw mounts. Use synthetic fixtures for CI and clear notebook outputs.
- Review staged files and full Git history for secrets/PII before sharing; use automated secret scanning and tests for output schemas. If leaked, restrict access, notify mentor/security, rotate exposed credentials and coordinate removal from history; do not assume deleting latest file removes history. Follow approved retention/deletion policy; do not invent retention periods.
- BRD marked confidential. Keep this document and derived schema restricted until written approval for public sharing; the dashboard's public repo instruction does not independently authorise confidential BRD details. Agree a safe public skeleton or authorised private repository with mentor.
- Document approved data handling decisions in the decision log.

## 10. Acceptance and traceability

| Requirements | Evidence / test |
|---|---|
| R1–R3, acceptance 1–2 | All 12 files reconcile to 31,845 source rows; repeated file produces no fact/report change; corrected version and reverse/random load order yield same canonical results; each attempt logged. |
| R4–R7 | Positive and negative synthetic test for every validation/correction code; multi-error row counted once; monthly counts by reason and sanitised examples. |
| R8–R10 | Documented SQL builds dimensions/facts/daily objects; uniqueness, FK integrity, row definition and row count tests. |
| R11–R14 | Known fixture results for volume, median/P90, backlog and age, SLA ratios; test zero denominators and date boundaries. |
| R15–R17 | Hand-count burst-main case; test six-hour boundary, cross-month grouping, missing locality and incident closure. |
| R18–R21 | Test continuous/working clocks, weekend, holiday, boundary, missing targets and exact deadline. |
| R22–R24 | Hand-calculate chosen month; compare April snapshot checksum before/after October; test rebuild from frozen manifest. |
| R25–R28 | Reproduce three selected dashboard figures via SQL; verify filters, zone access and mobile overdue list; proposed performance target two seconds per filter change (BRD should-have). |
| R29–R30 | Management report answers question, maximum six charts/three recommendations, limitations disclosed. |
| Annexure A / acceptance 7–8 | Privacy tests on schemas, logs and artifacts; clean-machine one-command replay with authorised inputs; CI tests per rule and measure. |
| Acceptance 10 | Live client walkthrough and each owner demonstrates/modifies own part. |

## 11. Open decisions and risks

| ID | Decision / question | Status and impact |
|---|---|---|
| O1 | RESOLVED vs CLOSED; pre-April fallback; R12 clock basis | BRD open; blocks final duration/SLA metrics. |
| O2 | Incident closure, six-hour anchor vs rolling, boundary and incident SLA | BRD closure open; grouping semantics proposed; blocks final incident measures. |
| O3 | Historical target changes and effective dates; holiday list; Contaminated Water clock conflict | BRD open/dependency; blocks approved SLA calculations. |
| O4 | Non-consumer zone assignment; Zone 7A; locality aliases and missing locality rules | BRD open; blocks safe grouping for affected records. |
| O5 | Tanker requests and exact leak categories | BRD open/clarification; affects scope and ranking. |
| O6 | September anomaly and accepted timestamp formats | BRD open; block September publication. |
| O7 | Duplicate vs correction precedence, reopen history and prior-period backlog | Additional design clarification; blocks confident historical reconstruction. |
| O8 | Monthly denominator, cutoff, unknown outcomes, frozen inputs and rounding | Additional clarification; blocks regulatory finalisation. |
| O9 | Source/targets schemas, identifier domain, approved value mappings | Screenshots reviewed; full CSVs and reference files still require profiling. |
| O10 | Public repository instruction vs confidentiality; hosting/auth and retention | Obtain written approval before sharing or deployment. |
| O11 | BRD dates (design 1 Dec, release 25 Dec) vs workspace deadline (5 Jan) | Confirm current day-7 deadline with team lead; do not silently substitute dates. |

Maintain decisions in `docs/decisions.md`: decision ID, date, question, approved answer, source/evidence, approver role, affected requirements, implementation/version impact. Treat client answers as requirements. Avoid recording personal contact data or confidential content in public Git. Risks: data gaps, ambiguous timestamps, nondeterministic corrections, snapshot drift, PII exposure and unapproved scope changes. Mitigate through explicit approval gates, input versioning, tests and restricted access. Week-3 change requests require impact, effort and risk response within two working days.

## 12. Review and approval

**Approval record:** Design version 0.3.0; approved commit SHA, approver, date and evidence reference pending.

| Role | Status | Evidence |
|---|---|---|
| Loader / checks / warehouse / measures / dashboard-report owners | Pending | Reviewed PR / team feedback |
| Mentor or client contact | Pending | Written approval reference and date |
| Team lead | Pending | Approval evidence recorded in workspace |

The design will be finalised following the profiling of all twelve monthly data files and the SLA targets file, clarification of outstanding client requirements, and technical review by the project team. Any agreed changes or approved deferrals will be documented, with the relevant table definitions, constraints and validation rules updated accordingly. The approved document version and corresponding Git commit SHA will be recorded upon final sign-off.