# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: faacaf9a4ba1916c4380b9b4b63db1a6be6ad017
Milestone: foundation open; local discovery dashboard and external metadata preparation.

## Implemented
- Existing CLI, SQLite storage/settings/backup, campaigns, local discovery, durable jobs, diagnostics, preview-only publishing and unverified desktop shell/bridge.
- Dashboard status contract v2 with aggregate real job states, no paths or lease tokens. React dashboard source consumes v2 and displays queue counts. Backend/frontend must be upgraded together.
- Metadata-only discovery protocol, fixture provider, provider-scoped creator filters, keyword and duration filters, bounded enumeration and deduplication. Discovery never grants reuse rights.
- Six additional regression tests.

## Validation
- Prior CI run 47542647280 at faacaf9a4ba1916c4380b9b4b63db1a6be6ad017 passed all four Linux/Windows Python 3.12/3.13 jobs (49 tests).
- Current 55-test suite awaits CI. No local execution claimed.
- Native frontend/runtime not compiled or validated. No actual network adapters, API calls, persistent external metadata or AI processing. Stored running counts include expired leases until recovery.
- Scheduler coordination, continuous workers and native gates remain open.

## Next
1. Verify latest CI and fix failures.
2. Add bounded scheduler coordination and metadata-only provider-specific parsers (mock fixtures first).
3. Design persistent external metadata and explicit reuse eligibility checks.
4. Complete feature registry and native testing.

No accounts connected or live publishing enabled.
