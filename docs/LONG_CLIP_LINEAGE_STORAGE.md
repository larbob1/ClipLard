# Advisory clip lineage storage design (schema 41)

Schema 41 installs the isolated metadata-only table transactionally. The DDL lives in
`cliplard/long_lineage_schema.py` and is exercised in disposable SQLite fixtures.
An explicitly confirmed advisory save CLI and read-only history are implemented; the desktop supports explicitly confirmed advisory saves and read-only history. Existing production tables remain unchanged.

## Record semantics

One metadata-only record per campaign, run and exact proposal. The primary
identity is the existing lineage digest. The source interval remains absolute;
the clip-local interval is zero to clip_audio_ms. No source path, transcript
text, model files, keywords, production candidate ID or publishing state is
stored. The projection digest alone does not verify inference or permission.
The composite foreign key rejects cross-campaign attribution. SQL checks are
structural, not proof that the digests or recorded configuration match the run.

## Persistence transaction

Require explicit advisory-save intent and exact review, proposal and lineage
digests. Acquire a writer transaction, reconstruct the exact journal and projection within
it, and recheck source/permission eligibility immediately before inserting.
Identical repeated saves must be idempotent; conflicting same-proposal rows
must fail closed. Never overwrite a row in the application API. A later
privacy-aware retention design must permit explicit removal; do not add
unconditional database immutability triggers. Historical records must never
be interpreted as current permission or production eligibility.

## Integration checklist

- Transactional migration, health inventory, backup column validation and
  historical downgrade fixtures integrated; validated in CI.
- Explicit CLI save revalidates current source eligibility and exact digest; bounded history checks canonical manifest digests but does not revalidate permission or journals.
- Keep legacy source-prefix transcripts and existing production foreign keys
  unchanged. Future caption/render adapters must consume explicit source
  origin and clip-local offsets; no automatic production conversion.
- Require native inference and media-duration evidence and a separate production
  authorization design before any promotion.

This is an advisory metadata save and history API, not a production adapter.

## Downstream coordinate compatibility

See [the advisory coordinate audit](ADVISORY_COORDINATE_AUDIT.md). The shared timestamp mapping does not authorize production processing.
