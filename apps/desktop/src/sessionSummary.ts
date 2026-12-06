// Presentation only: fixed operation labels and app-session status, never private references.
const labels={
  draft:"Draft creation",
  reservation:"Reservation",
  metadata:"Metadata revision",
  subtitle:"Subtitle revision",
  subtitleExport:"Subtitle export",
  timeline:"Timeline revision",
  caption:"Caption revision",
  branding:"Branding revision",
  learning:"Synthetic learning",
  metadataImport:"Metadata import",
} as const;
type SessionName=keyof typeof labels;
export type SessionSummaryState="idle"|"pending"|"uncertain"|"verified"|"saved";
export type SessionSummaryInput=Record<SessionName,SessionSummaryState>;
export function sessionSummary(states:SessionSummaryInput):string{
  const names=Object.keys(labels) as SessionName[];
  const groups=[
    {label:"Unverified; review recorded state before another attempt",items:names.filter(n=>states[n]==="uncertain")},
    {label:"Awaiting result",items:names.filter(n=>states[n]==="pending")},
    {label:"Local receipt recorded",items:names.filter(n=>states[n]==="verified"||states[n]==="saved")},
  ];
  const active=groups.filter(g=>g.items.length>0);
  return active.length===0?"No active local write sessions.":active.map(g=>g.label+": "+g.items.map(n=>labels[n]).join(", ")+".").join(" ");
}
