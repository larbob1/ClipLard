# ClipLard

Local-first automated video discovery, AI clipping, editing and authorized social publishing for Linux and Windows. No OpusClip or mandatory paid AI services.

**Status: v0.1.0 development foundation.** The current CLI registers local video candidates and stores their metadata in SQLite. It does not yet transcribe, render, download or publish videos.

## Try the foundation

Requires Python 3.12 or newer. From the repository root:

```sh
python -m cliplard --help
python -m cliplard status
python -m cliplard discover /path/to/your/videos
python -m unittest discover -s tests -v
```

Use `--data-dir PATH` before a subcommand to select an isolated data directory. Discovery records paths and file metadata only; it does not infer rights or upload files. Every candidate starts unverified. No external services, model downloads or account credentials are required.

See [ROADMAP.md](ROADMAP.md), [AGENTS.md](AGENTS.md) and [SECURITY.md](SECURITY.md). Only use permitted media acquisition and documented reuse rights. Live publishing requires explicit account authorization and is disabled by default.

A source license has not been selected yet; public repository visibility alone does not grant an open-source license.
