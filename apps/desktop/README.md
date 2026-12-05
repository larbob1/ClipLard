# Desktop shell

Tauri 2 / React / TypeScript development scaffold. Native execution and frontend builds remain unverified. The dashboard requests actual local source counts through a fixed read-only Tauri command; other metrics are unavailable until implemented. No generic shell command, external account access or publishing capability is exposed.

Requirements: Node.js 22, npm, Rust stable, Python 3.12+, and the OS prerequisites listed at https://v2.tauri.app/start/prerequisites/.

From the repository root, install the Python package into a dedicated virtual environment (non-editable install for isolated interpreter mode). Set CLIPLARD_PYTHON to the absolute path of that environment's Python executable in the process environment launching Tauri. Only use a trusted interpreter and installed package; do not set this to an untrusted executable. No HTTP service or token is required for this fixed native IPC command.

From apps/desktop, after reviewing dependency versions:

```sh
npm install
npm run build
npm run tauri dev
```

Dependency lockfiles and icons must be generated and reviewed before reproducible builds. Native packaging and GUI validation remain outstanding. Browser-only Vite preview will report backend unavailable because it has no Tauri IPC.
