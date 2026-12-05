import { useEffect, useState } from "react";
import { readBackendStatus, type BackendStatus } from "./backend";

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
  const [status, setStatus] = useState<BackendStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [request, setRequest] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    readBackendStatus().then(
      value => { if (!cancelled) setStatus(value); },
      () => { if (!cancelled) setStatus(null); },
    ).finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [request]);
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
        <header className="topbar"><span>Workspace / {active}</span><span className="status" role="status">{loading ? "Checking backend…" : status ? "Backend connected" : "Backend unavailable"}</span></header>
        <div className="content">
          <p className="eyebrow">CLIPLARD / DEVELOPMENT BUILD</p>
          <h1>{active}</h1><p className="muted">{description}</p>
          {active === "Dashboard" ? <>
            <section className="metrics" aria-label="System overview">
              {["Source videos", "Generated clips", "Queued jobs", "Published posts"].map((label, index) =>
                <article className="panel metric" key={label}><h2>{label}</h2><strong>{status && index === 0 ? status.source_videos : status && index === 2 ? status.queued_jobs : "—"}</strong><p>{index === 0 || index === 2 ? (status ? (index === 0 ? "Registered candidates" : "Local discovery only") : "Not connected") : "Not implemented"}</p></article>)}
            </section>
            <section className="panel"><h2>Application status</h2>
              <dl><dt>Backend</dt><dd>{status ? status.version : "Unavailable"}</dd><dt>Publishing</dt><dd>Disabled</dd><dt>AI processing</dt><dd>Not implemented</dd>
              {status && <><dt>Unverified sources</dt><dd>{status.unverified_sources}</dd><dt>Approved sources</dt><dd>{status.approved_sources}</dd><dt>Revoked sources</dt><dd>{status.revoked_sources}</dd></>}</dl>
              <button disabled={loading} onClick={() => setRequest(n => n + 1)}>Refresh status</button>
              {!status && !loading && <p>Install the backend and configure CLIPLARD_PYTHON in the desktop launch environment.</p>}
            </section>
            <section className="panel"><h2>Discovery queue</h2>
              {status ? <dl><dt>Queued</dt><dd>{status.queued_jobs}</dd><dt>Running state</dt><dd>{status.running_jobs}</dd><dt>Completed</dt><dd>{status.completed_jobs}</dd><dt>Failed</dt><dd>{status.failed_jobs}</dd><dt>Cancelled</dt><dd>{status.cancelled_jobs}</dd></dl> : <p>Backend unavailable.</p>}
              <p>Counts reflect stored job states. Expired leases are recovered by worker or recovery commands.</p>
            </section>
            <section className="panel"><h2>Getting started</h2><p>The desktop foundation is under development. The Python CLI supports local candidate discovery. No live publishing or account access is available.</p></section>
          </> : <section className="panel"><h2>Planned workspace</h2><p>This page is a navigation placeholder. Its controls and backend integration are not implemented.</p></section>}
        </div>
      </main>
    </div>
  );
}
