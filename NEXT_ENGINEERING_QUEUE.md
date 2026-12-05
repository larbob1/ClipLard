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

Cycle 140: N001 blocked because sandbox DNS cannot resolve github.com for complete checkout; verified local tsc 5.8.3 and Node v22.16.0. Advanced N002 cost response consistency: count/interval coverage invariants and exact BigInt half-up scenario arithmetic (mWh and currency microunits), wired into existing frontend response guard. Locally strict-typechecked the isolated new helper and executed 15 behavior assertions plus compiler diagnostic assertion, using the existing global TypeScript package; tested source blob f3b6ce943ad15e54ae3852b2ae1431a8f5cd18ba and test script blob 189974a670b028aa86a8cde78d4ddaa06073d453. Full frontend/backend.ts typecheck and native build not performed. N002 remains partial (maintenance and permission response review next). Static Python wiring regression pending.
