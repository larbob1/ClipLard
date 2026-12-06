# Advisory clip lineage storage design (schema 41)

Schema 41 installs the isolated metadata-only table transactionally. The DDL lives in
`cliplard/long_lineage_schema.py` and is exercised in disposable SQLite fixtures.
No application persistence API is enabled. Existing production tables remain unchanged.

## Record semantics

One metadata-only record per campaign, run and exact proposal. The primary
identity is the existing lineage digest. The source interval remains absolute;
the clip-local interval is zero to clip_audio_ms. No source path, transcript
text, model files, keywords, production candidate ID or publishing state is
stored. The projection digest alone does not verify inference or permission.
The composite foreign key rejects cross-campaign attribution. SQL checks are
structural, not proof that the digests or recorded configuration match the run.

## Future persistence transaction

Require explicit advisory-save intent and exact review, proposal and lineage
digests. Reconstruct the journal and projection; acquire a writer transaction
and revalidate all relevant journal/run/permission state before inserting.
Identical repeated saves must be idempotent; conflicting same-proposal rows
must fail closed. Never overwrite a row in the application API. A later
privacy-aware retention design must permit explicit removal; do not add
unconditional database immutability triggers. Historical records must never
be interpreted as current permission or production eligibility.

## Integration checklist

- Transactional migration, health inventory, backup column validation and
  historical downgrade fixtures integrated; regression execution pending.
- Define bounded history/read and explicit save APIs; verify current source
  eligibility and exact canonical digest before any write.
- Keep legacy source-prefix transcripts and existing production foreign keys
  unchanged. Future caption/render adapters must consume explicit source
  origin and clip-local offsets; no automatic production conversion.
- Require native inference and media-duration evidence and a separate production
  authorization design before any promotion.

This is an installed storage foundation, not a production adapter or write API.
