import { useState } from "react";

const sections = [
  ["Dashboard", "Overview of discovery, processing and publishing."],
  ["Campaigns", "Configure independent content campaigns and automation rules."],
  ["Discovery", "Monitor eligible sources and review discovered video candidates."],
  ["Source videos", "Manage local media and verify reuse permissions."],
  ["Clips", "Review generated clips, captions, framing and exports."],
  ["Processing", "Manage local AI jobs and resource limits."],
  ["Schedule", "Plan authorized posts and review upcoming publication slots."],
  ["Publishing", "Inspect publication outcomes and retry status."],
  ["Accounts", "Manage official social account integrations."],
  ["Local AI", "Configure transcription, inference and hardware resources."],
  ["Analytics", "Review authorized performance metrics."],
  ["Permissions", "Track licenses, attribution, expiration and takedowns."],
  ["Logs", "Inspect application activity and diagnostic events."],
  ["Settings", "Manage application preferences and data storage."],
] as const;

type Section = typeof sections[number][0];

export function App() {
  const [active, setActive] = useState<Section>("Dashboard");
  const description = sections.find(([name]) => name === active)?.[1];
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand"><span className="mark" aria-hidden="true">CL</span><div>ClipLard<small>LOCAL STUDIO</small></div></div>
        <nav aria-label="Application navigation">
          {sections.map(([name]) => (
            <button key={name} className={active === name ? "nav active" : "nav"}
              aria-current={active === name ? "page" : undefined} onClick={() => setActive(name)}>
              {name}
            </button>
          ))}
        </nav>
        <div className="sidebarFooter">v0.1.0 development<br />Local processing only</div>
      </aside>
      <main className="workspace">
        <header className="topbar"><span>Workspace / {active}</span><span className="status">Backend disconnected</span></header>
        <div className="content">
          <p className="eyebrow">CLIPLARD / DEVELOPMENT BUILD</p>
          <h1>{active}</h1><p className="muted">{description}</p>
          {active === "Dashboard" ? <>
            <section className="metrics" aria-label="System overview">
              {["Source videos", "Generated clips", "Queued jobs", "Published posts"].map(label =>
                <article className="panel metric" key={label}><h2>{label}</h2><strong>—</strong><p>Not connected</p></article>)}
            </section>
            <section className="panel"><h2>Application status</h2>
              <dl><dt>Backend</dt><dd>Not connected</dd><dt>Publishing</dt><dd>Disabled</dd><dt>AI processing</dt><dd>Not implemented</dd></dl>
            </section>
            <section className="panel"><h2>Getting started</h2><p>The desktop foundation is under development. The Python CLI supports local candidate discovery. No live publishing or account access is available.</p></section>
          </> : <section className="panel"><h2>Planned workspace</h2><p>This page is a navigation placeholder. Its controls and backend integration are not implemented.</p></section>}
        </div>
      </main>
    </div>
  );
}
