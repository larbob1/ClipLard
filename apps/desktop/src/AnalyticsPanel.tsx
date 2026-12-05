import {useState,useRef,useId} from "react";
import {readAnalytics,type AnalyticsDashboard} from "./backend";
const day=(s:string)=>Date.parse(s+"T00:00:00Z")/1000;
const date=(s:number)=>new Date(s*1000).toISOString().slice(0,10);
const number=(v:number|null)=>v===null?"Unknown":v.toLocaleString();
export function AnalyticsPanel(){
  const [campaign,setCampaign]=useState("");
  const [compare,setCompare]=useState("");
  const [start,setStart]=useState(()=>date(Math.floor(Date.now()/86400000)*86400-7*86400));
  const [end,setEnd]=useState(()=>date(Math.floor(Date.now()/86400000)*86400));
  const [result,setResult]=useState<AnalyticsDashboard|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const lock=useRef(false);
  const hintId=useId();
  const campaignValid=/^[0-9a-f]{32}$/.test(campaign);
  const compareValid=!compare||(/^[0-9a-f]{32}$/.test(compare)&&compare!==campaign);
  const datesValid=day(end)>day(start)&&day(end)-day(start)<=31*86400;
  const valid=campaignValid&&compareValid&&datesValid;
  async function load(){
    if(lock.current||!valid)return;
    lock.current=true;setBusy(true);setResult(null);setError("");
    try{setResult(await readAnalytics(campaign,compare||null,day(start),day(end)));}
    catch{setError("Synthetic analytics unavailable. Check campaign IDs and UTC dates.");}
    finally{lock.current=false;setBusy(false);}
  }
  const max=Math.max(1,...(result?.campaigns.flatMap(c=>c.days.map(d=>d.views??0))??[]));
  return <section className="panel"><h2>Synthetic analytics</h2>
    <p>Local fixture data only, not actual audience activity. Compare up to two campaigns over 31 UTC days. Date end is exclusive. Missing rows are not zero.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void load();}}>
      <label>Campaign ID<input required aria-invalid={!campaignValid} aria-describedby={hintId} value={campaign} disabled={busy} maxLength={32} onChange={e=>{setCampaign(e.target.value);setResult(null);setError("");}}/></label>
      <label>Comparison campaign (optional)<input aria-invalid={!compareValid} aria-describedby={hintId} value={compare} disabled={busy} maxLength={32} onChange={e=>{setCompare(e.target.value);setResult(null);setError("");}}/></label>
      <label>Start UTC date<input required type="date" aria-invalid={!datesValid} aria-describedby={hintId} value={start} disabled={busy} onChange={e=>{setStart(e.target.value);setResult(null);setError("");}}/></label>
      <label>End UTC date (exclusive)<input required type="date" aria-invalid={!datesValid} aria-describedby={hintId} value={end} disabled={busy} onChange={e=>{setEnd(e.target.value);setResult(null);setError("");}}/></label>
      <p id={hintId}>{!campaignValid?"Enter the 32-character lowercase hexadecimal campaign ID.":!compareValid?"Enter a different valid comparison campaign ID, or leave it blank.":!datesValid?"Choose a positive date range of up to 31 UTC days.":"Report selection is ready."}</p>
      <button type="submit" disabled={busy||!valid}>{busy?"Loading…":"View report"}</button>
    </form>
    <p role="status">{busy?"Loading synthetic analytics…":error|| (result?"Report loaded.":"")}</p>
    {result?.campaigns.map(c=><article className="campaign" key={c.campaign_id}>
      <h3>Campaign {c.campaign_id.slice(0,8)}</h3>
      <p>{c.summary.row_count} recorded draft-day rows · {c.summary.clip_count} clips</p>
      <dl><dt>Views (known rows)</dt><dd>{number(c.summary.metrics.views.sum)} ({c.summary.metrics.views.known_rows}/{c.summary.row_count})</dd>
        <dt>Watch time (known hours)</dt><dd>{c.summary.metrics.watch_ms.sum===null?"Unknown":(c.summary.metrics.watch_ms.sum/3600000).toFixed(2)}</dd>
        <dt>Average watch time (paired rows)</dt><dd>{c.average_watch_ms.value===null?"Unknown":(c.average_watch_ms.value/1000).toFixed(2)+" s"} ({c.average_watch_ms.paired_rows} paired rows)</dd>
        <dt>Completion fraction (paired rows)</dt><dd>{c.completion_fraction.value===null?"Unknown":(100*c.completion_fraction.value).toFixed(1)+"%"} ({c.completion_fraction.paired_rows} paired rows)</dd></dl>
      <h4>Daily views (shared comparison scale)</h4>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Daily synthetic views (scrollable)"><table><caption>Daily synthetic views</caption><thead><tr><th scope="col">UTC day</th><th scope="col">Views</th><th scope="col">Known rows</th><th scope="col">Relative views</th></tr></thead><tbody>
        {c.days.map(d=><tr key={d.day_utc}><td>{date(d.day_utc)}</td><td>{number(d.views)}</td><td>{d.views_known_rows}/{d.row_count}</td><td>{d.views===null?"Missing":<meter min={0} max={max} value={d.views} aria-label="Known daily views"/>}</td></tr>)}
      </tbody></table></div>
    </article>)}
    <p>Completion is a synthetic proxy, not a measured retention curve. CSV export is available through the local CLI; no network requests.</p>
  </section>;
}
