# ClipLard local validation

2026-12-05 (America/New_York) · Linux · upstream `main` at `db71d231c2339f25a51296e6a42dae68614cb65a`.

## Source and scope

`git clone https://github.com/larbob1/ClipLard.git work/ClipLard` created a separate checkout. `git ls-remote --symref origin HEAD refs/heads/dev/local-validation` confirmed the source SHA and that the isolated target branch did not yet exist. Both commands exited 0. `git status --porcelain` showed no source changes before staging the report. No dependencies or models were downloaded or installed. Media came from disposable synthetic fixtures. First-party Git operations were limited to this repository and the report branch. No accounts were connected and no media was published.

Commands below use the checkout root unless the desktop directory is specified. Paths that would identify the user, private temporary paths, event timestamps and unrelated diagnostics are omitted or replaced with placeholders. Scratch scripts ran outside the checkout.

## Host and toolchain

| Command | Exit | Result |
|---|---:|---|
| `cat /etc/os-release`; `uname -srmo`; `lscpu`; `free -h` | 0 each | CachyOS rolling, Linux 7.3.7-2-cachyos x86_64, AMD Ryzen 7 3700X (8 cores, 16 threads), 15 GiB RAM and 15 GiB swap reported |
| `lspci -nnk`; `lsmod` | 0 each | NVIDIA RTX 5060 Ti, active `nvidia` kernel driver, UVM/DRM/modeset modules loaded |
| `nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv` | 0 | NVIDIA GeForce RTX 5060 Ti, driver 620.85.02, 8151 MiB VRAM |
| `python --version`; `command -v python3.12 python3.13 python3.14` | 0 each | Python 3.14.10; only 3.14 found among these names |
| `node --version`; `npm --version` | 0 each | 26.14.0; 12.2.3 |
| `rustc --version`; `cargo --version` | 0 each | 1.100.1; 1.100.1 |
| `gcc --version`; `clang --version` | 0 each | 16.2.1; 23.1.5 |
| `git --version`; `sqlite3 --version`; `pkg-config --version` | 0 each | 2.56.1; 3.54.1; 3.0.11 |
| `pkg-config --modversion gtk+-3.0`; `pkg-config --modversion libsoup-3.0`; `pkg-config --modversion librsvg-2.0` | 0 each | 3.24.52; 3.8.1; 2.63.4 |
| `pkg-config --modversion webkit2gtk-4.1`; `pkg-config --modversion javascriptcoregtk-4.1`; `pkg-config --modversion ayatana-appindicator3-0.1` | 1 each | Each package was missing from pkg-config's search path |

## Python regression suite

`/usr/bin/bash -c "time PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v"` exited 0. 837 discovered, 835 passed, 2 skipped, 0 failed. Unittest measured 17.825 s and shell wall time was 18.850 s. The skips were both in `test_desktop_compiler_checks.DesktopCompilerChecks`, with the reason “Node or installed TypeScript compiler unavailable; no installation attempted”. An earlier timing wrapper exited 127 because `/usr/bin/time` was absent.

The suite was repeated with the installed VS Code TypeScript module discoverable through the test's expected layout. In an empty scratch directory, `../compiler/lib/typescript.js` was symlinked to `/usr/share/code/resources/app/extensions/node_modules/typescript/lib/typescript.js`, and `../compiler/bin/tsc` was an empty executable discovery marker. The test loads the module directly; the marker was never invoked.

`bash -c 'time PATH="$PWD/../compiler/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v'` exited 0 with **837 passed, 0 failed, 0 skipped**. Unittest measured 20.777 s and shell wall time was 21.229 s.

Seven native synthetic cases passed, covering source CPU rendering, vertical and caption profiles, dynamic scripted crop sampling, interview/blur layouts, libass, and normalized A/V stream timing.

## Frontend and native desktop

Run from `apps/desktop`. The bundled compiler path used for syntax, contract checks and API type checking was `/usr/share/code/resources/app/extensions/node_modules/typescript/lib/typescript.js` (6.0.3; the project requests ~5.8.3).

| Command | Exit | Result |
|---|---:|---|
| `npm --offline --logs-max=0 ls --depth=0` | 1 | `ELSPROBLEMS`, all 8 declared dependencies missing, including React, React DOM, their types, Tauri API/CLI, TypeScript and Vite |
| `npm --offline --logs-max=0 run check:source` | 1, then 0 | Initial `MODULE_NOT_FOUND: typescript`. With `CLIPLARD_TYPESCRIPT_MODULE` set to the bundled module, 30 TS/TSX files and 57 local imports checked, zero parser/local import errors |
| `npm --offline --logs-max=0 run test:cost-contract` | 0 | Passed; script reports no count |
| `npm --offline --logs-max=0 run test:review-contract` | 0 | 31 cases passed |
| `npm --offline --logs-max=0 run test:schedule-consistency` | 0 | 16 assertions passed |
| `npm --offline --logs-max=0 run test:clip-consistency` | 0 | 123 assertions passed |
| `npm --offline --logs-max=0 run test:queue-contract` | 0 | 49 assertions passed |
| `node /usr/share/code/resources/app/extensions/node_modules/typescript/lib/tsc.js --noEmit --pretty false` | 1 | `MODULE_NOT_FOUND`; VS Code ships the compiler API at this location but lacks this CLI entry point |
| `env CLIPLARD_TYPESCRIPT_MODULE=/usr/share/code/resources/app/extensions/node_modules/typescript/lib/typescript.js node ../../../typecheck.cjs` | 1 | Loaded project tsconfig using the bundled API and collected no-emit diagnostics across 30 files. See below |
| `npm --offline --logs-max=0 run build` | 127 | `sh: line 1: tsc: command not found`. Vite stage blocked |
| `npm --offline --logs-max=0 run tauri -- build --no-bundle` | 127 | `sh: line 1: tauri: command not found` |
| `env CARGO_NET_OFFLINE=true cargo build --offline --manifest-path src-tauri/Cargo.toml` | 101 | `no matching package named 'tauri' found` in cached crates.io index. Native compilation blocked at dependency resolution |

The contract runs used the bundled module override. The API typecheck used `ts.getParsedCommandLineOfConfigFile("tsconfig.json", {noEmit: true}, ...)`, `ts.createProgram` and `ts.getPreEmitDiagnostics`. Counts by code were TS2307=26, TS2322=8, TS2339=14, TS2451=2, TS2875=23, TS2882=1, TS7006=159, TS7026=2076, TS7053=7. Missing React/JSX and other declarations make the full diagnostic count unsuitable as a defect count. Two actionable source findings in `src/backend.ts` are the duplicated block-scoped `resourceReasons` declaration at lines 470 and 840 (TS2451) and access to `schema_version` at line 482 after a type predicate whose return type omits that property (TS2339).

Desktop launch, interactive navigation and Tauri-to-Python IPC were blocked. Direct backend smoke `env PYTHONDONTWRITEBYTECODE=1 python -m cliplard --data-dir ../backend-smoke desktop-status --page 0` exited 0, returning contract schema 2, page 0, zero campaigns and publishing disabled in an empty disposable database. The first hardware/CLI invocations accidentally initialized ClipLard's previously absent default app-data directory. The generated directory was moved into scratch, and both checks were repeated with the explicit scratch data directory.

## Native media and local inference

| Command/check | Exit | Result |
|---|---:|---|
| `ffmpeg -version`; `ffprobe -version` | 0 each | Both n9.1 |
| `env PYTHONDONTWRITEBYTECODE=1 python -m cliplard --data-dir ../backend-smoke hardware-check --ffmpeg /usr/bin/ffmpeg --test-gpu` | 0 | libx264 and h264_nvenc both advertised; actual two-frame NVENC preflight passed |
| `nvcc --version` | 127 | Command unavailable; driver API separately tested |
| Python ctypes CUDA probe below | 0 | `cuInit`, `cuDriverGetVersion` and `cuDeviceGetCount` returned 0; driver API 13050 (13.5), one device |
| Python metadata/module probe below | 0 | Faster-Whisper, CTranslate2, OpenCV/cv2, Torch, NumPy and setuptools unavailable in Python 3.14; pip 26.3. Loader found libcuda.so.1 and libnvidia-encode.so.1; no libcudart or libcudnn found |
| `pacman -Q opencv python-opencv cuda cudnn webkit2gtk-4.1 ollama typescript vite` | 1 | All queried package names absent from the installed package database |
| `ollama --version` | 127 | Command unavailable |
| `curl --noproxy '*' -fsS --max-time 3 http://127.0.0.1:11434/api/version` | 7 | Could not connect to default local Ollama port |

Exact Python probes.

```sh
python -c 'from ctypes import CDLL, byref, c_int; c=CDLL("libcuda.so.1"); v=c_int(); n=c_int(); result=[c.cuInit(0),c.cuDriverGetVersion(byref(v)),c.cuDeviceGetCount(byref(n))]; print(f"CUDA return codes={result}, driver API={v.value}, devices={n.value}"); raise SystemExit(any(result))'
python -c 'import importlib.metadata as m, importlib.util as u, ctypes.util as c; names=("faster-whisper","ctranslate2","opencv-python","opencv-python-headless","opencv-contrib-python","torch","numpy","setuptools","pip"); installed={d.metadata["Name"].lower(): d.version for d in m.distributions() if d.metadata["Name"]}; print({n:installed.get(n,"absent") for n in names}); print({n:bool(u.find_spec(n)) for n in ("cv2","faster_whisper","ctranslate2")}); print({n:c.find_library(n) for n in ("cuda","cudart","cudnn","nvidia-encode")})'
```

Actual CPU/CUDA Faster-Whisper transcription, native OpenCV inference and Ollama model scoring were skipped because the corresponding runtimes were unavailable. Adapter regressions ran as part of the offline suite. No model cache inspection was needed after those dependency checks.

### ClipLard CPU and GPU rendering

`env PYTHONPATH=.:tests PYTHONDONTWRITEBYTECODE=1 python ../render_pair.py` reused `test_renderer.RendererTests` for a disposable eligible candidate and fixture transcript. It called the production `render_candidate` with `allow_cpu_fallback=False`, FFmpeg and FFprobe from `/usr/bin`, and three unique destinations per profile. Source generation used the command below (exit 0, 0.314 s). The first attempt omitted `-y`; FFmpeg exited 239 with “File exists” because the isolated fixture had pre-created its scratch input, and the wrapper exited 1. The corrected wrapper exited 0.

```sh
/usr/bin/ffmpeg -y -hide_banner -v error -f lavfi -i testsrc2=size=1920x1080:rate=30 -f lavfi -i sine=frequency=440:sample_rate=48000 -t 4 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac '<temporary>/source.mp4'
```

| Profile | Successful renders | Elapsed seconds | Median | Bytes per output |
|---|---:|---|---:|---:|
| `source-h264-aac-v1` (libx264 CPU) | 3/3 | 1.196, 1.102, 1.118 | 1.118 s | 1,594,327 |
| `source-nvenc-aac-v1` (NVENC) | 3/3 | 1.938, 1.930, 1.869 | 1.930 s | 2,432,053 |

All six outputs passed the renderer's probe/decode validation and reported 2.000 s, 1920×1080, 30 fps and audio. Timings were end-to-end wall durations around `render_candidate`, including probe/QC and GPU preflight where applicable. CPU ran first; the regression run overlapped and the profiles use different encoding settings. These are local smoke timings for a short clip.

## DEFERRED.md disposition

| Items | Session disposition |
|---|---|
| D010 | The host's NVENC compatibility and synthetic CPU/GPU benchmark now have resolution evidence for this FFmpeg/driver pair and the tested source profiles. Other GPU profiles and production-size workloads remain unverified. |
| D012, D019, D021 | Native FFprobe works on synthetic render inputs/outputs, and the suite adds native caption/libass and normalized A/V timing evidence. Desktop inspection execution/reconciliation, edited-revision caption integration, glyph/overlay checks and measured LUFS/true peak remain open. |
| D016–D018, D020, D022–D024 | Synthetic dynamic-crop, compositing and render-side decode evidence narrows native media uncertainty. Detector-backed crop workflow, edited timeline render, preview IPC, production branding linkage, render cancellation, decoded export QC and GPU policy/telemetry calibration still require implementation or dedicated validation. |
| D002, D004, D007, D028, D029, D031, D032 | Fresh full checkout and compiler-backed source/contracts are verified. Fix the reported TypeScript source errors and resolve frontend/native dependencies before the native navigation, IPC, accessibility, security and packaging checks. No lockfiles or icons were generated. |
| D003 | Linux Python 3.14 evidence for this SHA. The recorded Python 3.12/3.13 Windows/Linux CI baseline concerns a different SHA; no local run at those versions or on Windows. |
| D009, D011, D013–D015 | CUDA driver initialized. Faster-Whisper, CTranslate2, cv2, Ollama and model-backed transcription, detection, diarization and scoring gates remain open. Long transcription still needs its production worker and downstream integration. |
| D025–D027, D030 | Continuous native worker/scheduler tests, provenance and real metric calibration, power attribution and historical archive/representative workload validation remain open. Two-second render timings do not measure energy. |
| D001, D005, D006, D008 | Owner license decision, authorized real provider/API validation, the original inventory and provider retention/live refresh remain outside the collected local evidence. |

Repository change planned for `refs/heads/dev/local-validation` is one commit with only this report above the validated SHA. The target was verified by `GIT_TERMINAL_PROMPT=0 git push --dry-run origin HEAD:refs/heads/dev/local-validation` (exit 0 before the report commit). No merge or main update was requested.
