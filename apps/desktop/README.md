# Desktop shell

This is a Tauri 2 / React / TypeScript development scaffold. Navigation works in source; native execution and frontend builds still require validation. Dashboard metrics are deliberately unavailable until a real backend connection exists. No commands, shell plugin, credentials or publishing access are exposed.

Requirements: Node.js 22, npm, Rust stable, and the OS dependencies listed at https://v2.tauri.app/start/prerequisites/.

From this directory, after reviewing dependency versions:

```sh
npm install
npm run build
npm run tauri dev
```

The frontend and Rust dependency lockfiles must be generated and reviewed before reproducible CI or release builds. Do not treat this scaffold as a packaged release. Native bridge, app icon, packaging and test automation are outstanding.
