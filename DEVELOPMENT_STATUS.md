# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 7f5bc18aaf67e417ed7cfae1b0f1e9d94dda23c5

## Implemented
- Cycle 395: cycle 394 desktop CI 47648341190 passed; Python matrix 47648341186 failed all four jobs, Linux 3.13 showed one fixed IPC inventory failure (missing frontend caller), 1215 tests, 22 skips. Added strict bounded short-caption frontend contract and fixed backend wrapper, preserving full IPC inventory guard. Validates exact scopes, cues, flags, revision/approval history, encoder diagnostic shape, plan and receipts; independently hashes canonical revision and plan, not actual encoded bytes. Added isolated synthetic contract suite. No UI or app-session guard yet. New CI pending.
- Cycle 394: cycle 392 and 393 Python matrices (47639439544, 47639679270) each passed all four Linux/Windows 3.12/3.13 jobs. Added fixed native short-caption editor route with exact mode fields, scoped identifiers, revision/approval references, bounded ordered cues and explicit confirmation; fixed 32 KiB stdin and one CLI command. Python remains authoritative for Unicode categories, eligibility, actual duration, and atomic receipt checks. Added static routing regression and updated handler inventory. No frontend caller, native execution, rendering or publishing. New CI pending.
- Cycle 393: cycle 390 Python CI 47638908770 all four passed; cycle 392 desktop CI 47639439524 passed; both Linux jobs in Python CI 47639439544 passed, Windows pending at inspection.
- R009 bounded existing-only short-candidate caption editor CLI, reused legacy open/save/approve transaction bodies, exact base/head/approval fences, read-only preparation and SRT/ASS digest/layout diagnostics, separate confirmed append and approval with receipt checks and bounded response before commit. Initial recorded segment/word cues remain candidate-relative; manual cues are not transcript evidence. Desktop limit 100 cues and 32 KiB request, larger revisions use existing CLI. Style compilation is diagnostic only; no saved style, source or transcript mutation, rendering or publication. Added three synthetic regression methods. New CI pending; native bridge and UI remain outstanding.

## Next
1. Verify cycle 395 Python and desktop CI; correct failures first.
2. R009 caption editing and style preview interface.
3. R009 app-session write guards and historical recorded recovery.
4. Existing native, real media/model, original inventory, licensing and restart durability remain deferred.

NOT RELEASE READY.
