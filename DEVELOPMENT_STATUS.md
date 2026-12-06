# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: c90d1903016f44b68927efb745a16b80b6c5542c

## Implemented
- Cycle 375: cycle 374 desktop CI 47631637790 passed; cycle 373 Python CI three jobs passed, remaining Windows job pending at inspection. R005 staged metadata-only transcript and recorded-complete long-run inventory CLI, 25-row pages, 10000-record cap, stable ordering, exact scoped IDs, expected window index checks and no payload/media inspection. Added real synthetic database and CLI pagination tests and recorded window completeness tests. New Python CI pending. No native inventory bridge, eligibility grant, schema or publication changes.

## Next
1. Verify cycle 375 Python CI and correct regressions first.
2. R005: connect bounded inventory to desktop bridge, strict frontend contract and explicit current-page selection, retaining manual fallback.
3. R005 complete long-run integration regression; then R006 metadata-only discovery import.
4. Native acceptance and restart durability remain deferred.

NOT RELEASE READY.
