import {highlightTimeline,formatTimelineTime,TIMELINE_WIDTH} from "./highlightTimeline";
import {type LongHighlightProposal} from "./longHighlightContract";

/** Exact interval proportions. The ranked table supplies readable details for tiny spans. */
export function HighlightTimeline({totalMs,candidates}:{totalMs:number;candidates:readonly LongHighlightProposal[]}){
  const spans=highlightTimeline(totalMs,candidates);
  const covered=spans.reduce((sum,p)=>sum+p.end_ms-p.start_ms,0);
  return <figure>
    <figcaption>Suggested clip positions across the recording</figcaption>
    <svg viewBox="0 0 1000 56" width="100%" height="56" role="img" aria-label="Proportional overview of advisory clip intervals" preserveAspectRatio="none">
      <rect x={0} y={12} width={TIMELINE_WIDTH} height={32} fill="currentColor" opacity={0.12}/>
      {[0,250,500,750,1000].map(x=><line key={x} x1={x} x2={x} y1={8} y2={48} stroke="currentColor" opacity={0.35}/>)}
      {spans.map(p=><rect key={p.rank} x={p.x} y={12} width={p.width} height={32} fill="currentColor">
        <title>{`Rank ${p.rank}: ${formatTimelineTime(p.start_ms)} – ${formatTimelineTime(p.end_ms)}, score ${candidates[p.rank-1].score}/100`}</title>
      </rect>)}
    </svg>
    <p>Start {formatTimelineTime(0)} · Midpoint {formatTimelineTime(Math.floor(totalMs/2))} · End {formatTimelineTime(totalMs)}</p>
    <p>{spans.length} nonoverlapping suggestions · {(covered/1000).toFixed(3)} seconds suggested ({(covered/totalMs*100).toFixed(2)}% of recording).</p>
    <p>Very short intervals may be narrower than a screen pixel. Exact positions, durations and ranks are listed in the table below. No playback or editing.</p>
  </figure>;
}
