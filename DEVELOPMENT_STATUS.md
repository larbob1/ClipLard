# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: e0131e9eb8a7024bef1722d54d1dd4597d34ce74

## Implemented
- Cycle 387: cycle 386 Python CI 47637885591 both Linux jobs failed only the outdated R001–R006 evidence-inventory assertion (1206 discovered, one failure, 22 skipped on Linux 3.13); new metadata library tests passed. Corrected exact queue guard to preserve R001–R013 once each, retaining scope and gate checks. Windows pending at inspection.
- R007 fixed native metadata library route, strict request/selection/page/identity/order/retention-count response checks, independent Unicode scalar ordering for SQLite BINARY identity ordering, bounded frontend wrapper and isolated tests. Search is not independently re-evaluated against truncated titles. Native and strict compiler acceptance unverified; new CI pending. No schema, deletion, acquisition or publication change.

## Next
1. Verify cycle 387 Python and desktop CI; correct regressions first.
2. R007 interactive scoped metadata browse and retention preview interface, explicit refresh after import and stale scope handling.
3. R008/R009 non-destructive clip timeline and short-caption editors.
4. Existing native, model/media, original inventory, licensing and restart-durable recovery gates remain deferred.

NOT RELEASE READY.
