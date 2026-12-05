# Next independent engineering queue

Created after F001–F015 implementation, 2026-12-05. These are distinct follow-up tasks, not additional original features or release approval. Inspect current source and CI; correct regressions first. Do not install dependencies, access user media, connect live accounts, or release without authorization. Continue nonblocked work when external validation is unavailable.

| ID | Priority | Work | Acceptance boundary |
|---|---|---|---|
| N001 | P0 | Run the existing TypeScript syntax/import checker against the complete trusted source tree with the available local compiler; record exact source commit and compiler version, fix observed syntax/import errors. | Parser only unless real dependencies are already present. No fabricated native build. |
| N002 | P0 | Review frontend response contracts for cost/maintenance/permission reports, including malformed nested fields, partial states and unit conversion. Add offline focused tests using available tools. | No arbitrary IPC, dependency installation or runtime claim. |
| N003 | P1 | Audit fixed desktop IPC request/response inventory and diagnostic error handling across newly added reviews. Verify scope, command bounds and no unintended database initialization. | Static and Python fixture evidence only until native checks are run. |
| N004 | P1 | Integrate read-only scheduler and offline calendar summaries into the desktop source using fixed typed IPC, preserving mock-only boundaries. | No worker dispatch, account changes, retries or reconciliation. |
| N005 | P1 | Integrate revision-bound timeline/composition and export quality previews into desktop source with stale-reference handling. | No actual rendering or automatic approval. |
| N006 | P2 | Extend offline fixture end-to-end coverage for current read-only preflights and diagnostics, including revocation, changed assets and interrupted ownership. | Fixture only; no real inference or encoding claim. |

Native frontend build, WebView and hardware testing remain D002/D007/D009/D010/D031/D032. Licensing and real platform eligibility remain D001/D005. D006 still needs the original inventory. A new queue does not waive release gates.
