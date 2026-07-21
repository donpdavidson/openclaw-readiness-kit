# OpenClaw Readiness Kit

A generic, mock-only kit for deployment preflight, acceptance proof, configuration drift review, and rollback planning.

## Problem

A deployment can look complete while acceptance evidence, rollback ownership, or configuration alignment is incomplete. This kit keeps readiness claims tied to explicit mock evidence.

## Architecture

```mermaid
flowchart LR
  A[Mock candidate] --> B[preflight function]
  B --> C[Preflight Result]
  D[Mock baseline and candidate] --> E[detect_drift function]
  E --> F[Drift Result]
  G[Acceptance rows] --> H[evaluate_matrix function]
  H --> I[Matrix Result]
  C -. independently reviewed .-> J[Human decision outside this kit]
  F -. independently reviewed .-> J
  I -. independently reviewed .-> J
```

The three functions are independent checks. The kit does not implement the diagram as an automatic deployment pipeline.

## Kit contents

- `src/readiness.py`: mock preflight, drift, and matrix evaluation
- `fixtures/`: synthetic baseline and candidate configurations
- `templates/acceptance-proof-matrix.md`: claim-to-evidence template
- `templates/rollback-plan.md`: rollback decision template with no production commands
- `examples/`: PASS, PARTIAL, and BLOCKED evidence examples
- `tests/`: standard-library automated tests

## Setup

Requirements: Python 3.11 or newer.

```bash
python3 -m unittest discover -s tests -v
```

There are no third-party dependencies. See `DEPENDENCIES.md`.

## Example

```bash
python3 scripts/example.py
```

The example independently runs preflight, compares two synthetic JSON files, and evaluates two required claims.

Preflight accepts only the documented five-key schema and rejects malformed roots, unknown or missing keys, noncanonical owner labels, unsafe modes, and booleans masquerading as integer agent counts. Drift comparison is type-sensitive and also fails closed when either side is schema-invalid. Matrix rows require exact fields, nonblank claims and evidence, a real boolean `required` value, and a recognized status. `NOT_IN_SCOPE` is permitted only for optional rows.

## Proof command

```bash
python3 scripts/proof.py
```

Machine-readable outputs are written to `evidence/proof.json` and `evidence/example.json`.

## Limitations

- This kit does not deploy, restart, back up, restore, or connect to an environment.
- Mock checks do not establish production safety, compliance, uptime, or recoverability.
- A rollback plan is incomplete until a qualified owner validates it in the target environment.
- OpenClaw versions and deployment layouts vary and must be checked separately.
- A matrix with no required rows is `BLOCKED`; optional rows alone cannot produce readiness `PASS`.
- A required `NOT_IN_SCOPE` row is `BLOCKED`, not `PARTIAL`, because required acceptance work cannot be excluded by labeling.
- Matrix validation checks structure and status semantics. It does not prove that a cited evidence statement is true.

## Privacy and safety boundary

All configurations and examples are fictional. Every reviewed Python file passes the bounded static network-risk scan, and the kit contains no production command, address, account identifier, token, domain, client record, or runtime mutation path. This static result is not proof of runtime impossibility.
