import {useState,useRef,useId,useEffect} from "react";
import {readAnalytics,readBackendStatus,type AnalyticsDashboard,type BackendStatus} from "./backend";
import {chooseAnalyticsCampaign,validAnalyticsChoices,validAnalyticsDates,reviewSelection,type AnalyticsChoices} from "./campaignReviewSelection";
const day=(s:string)=>Date.parse(s+"T00:00:00Z")/1000;
const date=(s:number)=>new Date(s*1000).toISOString().slice(0,10);
const number=(v:number|null)=>v===null?"Unknown":v.toLocaleString();
export function AnalyticsPanel(){
  const [choices,setChoices]=useState<AnalyticsChoices>({primary:null,comparison:null});
  const [page,setPage]=useState(0);
  const [records,setRecords]=useState<BackendStatus|null>(null);
  const [browsing,setBrowsing]=useState(true);
  const [browseError,setBrowseError]=useState("");
  const [candidate,setCandidate]=useState("");
  const [browseRevision,setBrowseRevision]=useState(0);
  useEffect(()=>{
    let cancelled=false;
    readBackendStatus(page).then(v=>{if(!cancelled)setRecords(v);},
      ()=>{if(!cancelled){setRecords(null);setBrowseError("Campaign page unavailable. Retry the local campaign list.");}})
      .finally(()=>{if(!cancelled)setBrowsing(false);});
    return()=>{cancelled=true;};
  },[page,browseRevision]);
  const [start,setStart]=useState(()=>date(Math.floor(Date.now()/86400000)*86400-7*86400));
  const [end,setEnd]=useState(()=>date(Math.floor(Date.now()/86400000)*86400));
  const [result,setResult]=useState<AnalyticsDashboard|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const lock=useRef(false);
  const hintId=useId();
  const datesValid=validAnalyticsDates(day(start),day(end));
  const campaignValid=validAnalyticsChoices(choices);
  const valid=campaignValid&&datesValid&&!browsing&&records!==null;
  const browser=reviewSelection(records,browsing,candidate);
  function clearReport(){setResult(null);setError("");}
  function browse(next:number){
    if(lock.current||browsing)return;
    setBrowsing(true);setRecords(null);setCandidate("");setBrowseError("");setPage(next);
    setBrowseRevision(n=>n+1);
  }
  function choose(role:keyof AnalyticsChoices){
    if(lock.current||browsing||!browser.selected)return;
    setChoices(current=>chooseAnalyticsCampaign(current,records,browsing,candidate,role));
    clearReport();
  }
  function clearChoice(role:keyof AnalyticsChoices){
    if(lock.current)return;
    setChoices(current=>({...current,[role]:null}));clearReport();
  }
  async function load(){
    if(lock.current||!valid||!choices.primary)return;
    lock.current=true;setBusy(true);setResult(null);setError("");
    try{setResult(await readAnalytics(choices.primary.id,choices.comparison?.id??null,day(start),day(end)));}
    catch{setError("Synthetic analytics unavailable. Check campaign IDs and UTC dates.");}
    finally{lock.current=false;setBusy(false);}
  }
  const max=Math.max(1,...(result?.campaigns.flatMap(c=>c.days.map(d=>d.views??0))??[]));
  return <section className="panel"><h2>Synthetic analytics</h2>
    <p>Local fixture data only, not actual audience activity. Compare up to two campaigns over 31 UTC days. Date end is exclusive. Missing rows are not zero.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void load();}}>
      <div className="campaign" aria-busy={browsing}>
        <h3>Browse campaigns</h3>
        <label>Campaign on this page<select value={browser.selected} disabled={busy||browsing||!records?.campaigns.length}
          onChange={e=>setCandidate(e.target.value)}>
          <option value="">Select a campaign</option>
          {!browsing&&records?.campaigns.map(c=><option key={c.id} value={c.id}>{c.name} ({c.id})</option>)}
        </select></label>
        <p role="status">{browsing?"Loading campaign page…":browseError||(records?.campaign_count?
          "Page "+(records.page+1)+" of "+Math.ceil(records.campaign_count/records.page_size):"No campaigns registered.")}</p>
        <div className="toolbar">
          <button type="button" disabled={busy||!browser.previous} onClick={()=>browse((records?.page??0)-1)}>Previous campaigns</button>
          <button type="button" disabled={busy||!browser.next} onClick={()=>browse((records?.page??0)+1)}>Next campaigns</button>
          {browseError&&<button type="button" disabled={busy||browsing} onClick={()=>browse(page)}>Retry campaign list</button>}
        </div>
        <div className="toolbar">
          <button type="button" disabled={busy||!browser.selected||candidate===choices.comparison?.id} onClick={()=>choose("primary")}>Use as primary</button>
          <button type="button" disabled={busy||!browser.selected||candidate===choices.primary?.id} onClick={()=>choose("comparison")}>Use for comparison</button>
        </div>
        <p>Selections persist while browsing other pages. Choose two different campaigns or leave comparison empty. Global status refresh clears these selections.</p>
      </div>
      <div className="campaign"><h3>Selected campaigns</h3>
        <p>Primary: {choices.primary?<>{choices.primary.name} (<code>{choices.primary.id}</code>)</>:"None selected"}</p>
        <p>Comparison: {choices.comparison?<>{choices.comparison.name} (<code>{choices.comparison.id}</code>)</>:"None (optional)"}</p>
        <div className="toolbar">
          <button type="button" disabled={busy||!choices.primary} onClick={()=>clearChoice("primary")}>Clear primary</button>
          <button type="button" disabled={busy||!choices.comparison} onClick={()=>clearChoice("comparison")}>Clear comparison</button>
        </div>
      </div>
      <label>Start UTC date<input required type="date" aria-invalid={!datesValid} aria-describedby={hintId} value={start} disabled={busy} onChange={e=>{setStart(e.target.value);setResult(null);setError("");}}/></label>
      <label>End UTC date (exclusive)<input required type="date" aria-invalid={!datesValid} aria-describedby={hintId} value={end} disabled={busy} onChange={e=>{setEnd(e.target.value);setResult(null);setError("");}}/></label>
      <p id={hintId}>{!campaignValid?"Choose a primary campaign and optionally a different comparison campaign.":!datesValid?"Choose a supported positive date range of up to 31 UTC days.":browsing||!records?"Wait for a valid campaign page or retry the list.":"Report selection is ready."}</p>
      <button type="submit" disabled={busy||!valid}>{busy?"Loading…":"View report"}</button>
    </form>
    <p role="status">{busy?"Loading synthetic analytics…":error|| (result?"Report loaded.":"")}</p>
    {result?.campaigns.map(c=><article className="campaign" key={c.campaign_id}>
      <h3>{c.campaign_id===choices.primary?.id?(choices.primary?.name??"Campaign"):choices.comparison?.name??"Campaign"}</h3><p>Campaign ID: <code>{c.campaign_id}</code></p>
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
