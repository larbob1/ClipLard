import {useState,useRef,useId} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readScheduleReview,type ScheduleReview,type ScheduleReviewMode} from "./backend";
import {MockDraftPanel} from "./MockDraftPanel";
import {RecordedAttemptPanel} from "./RecordedAttemptPanel";
import {calendarAttemptReference,type SlotRecoveryReference} from "./reservationContract";
import {selectCalendarDraft,type CalendarDraftTarget} from "./draftInventoryContract";
import {useInlineFocus} from "./useInlineFocus";
const human=(s:string)=>s.replaceAll("_"," ");
const time=(s:number|null)=>s===null?"None recorded":new Date(s*1000).toISOString();
export function ScheduleReviewPanel({mode,source}:{mode:ScheduleReviewMode;source:CampaignReviewSource}){
  const [cid,setCid]=useState("");
  const [storedResult,setResult]=useState<ScheduleReview|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [draftTarget,setDraftTarget]=useState<CalendarDraftTarget|null>(null);
  const [attemptTarget,setAttemptTarget]=useState<SlotRecoveryReference|null>(null);
  const focus=useInlineFocus(draftTarget!==null||attemptTarget!==null);
  const lock=useRef(false),hint=useId();
  const valid=reviewSelection(source.status,source.loading,cid).selected!=="";
  const result=valid&&storedResult?.mode===mode&&storedResult.report.campaign_id===cid?storedResult:null;
  async function load(page:number){
    if(lock.current||!valid||!Number.isInteger(page)||page<0||page>=40)return;
    lock.current=true;setBusy(true);setError("");setResult(null);setDraftTarget(null);setAttemptTarget(null);
    try{setResult(await readScheduleReview(mode,cid,page));}
    catch{setError("Review unavailable. Check the campaign identifier and local database.");}
    finally{lock.current=false;setBusy(false);}
  }
  function selectDraft(id:string,button:HTMLButtonElement){
    if(lock.current||busy||!valid||draftTarget||attemptTarget||result?.mode!=="calendar"||result.report.campaign_id!==cid)return;
    const target=selectCalendarDraft(cid,result.report.items,id);
    if(target){focus.remember(button);setDraftTarget(target);}
  }
  function selectAttempt(id:string,button:HTMLButtonElement){
    if(lock.current||busy||!valid||draftTarget||attemptTarget||result?.mode!=="calendar"||result.report.campaign_id!==cid)return;
    const rows=result.report.items.filter(item=>item.draft_id===id);
    const target=rows.length===1?calendarAttemptReference(cid,rows[0]):null;
    if(target){focus.remember(button);setAttemptTarget(target);}
  }
  return <section className="panel"><h2 ref={focus.fallback} tabIndex={-1}>{mode==="scheduler"?"Scheduler readiness":"Offline publication calendar"}</h2>
    <p>{mode==="scheduler"?"Recorded policy and ownership only. No dispatch, live process verification or worker recovery.":"Mock reservations and attempt records only. No live account access, posting, retry or reconciliation."}</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void load(0);}}>
      <CampaignReviewSelector source={source} value={cid} busy={busy} onChange={id=>{setCid(id);setResult(null);setError("");setDraftTarget(null);setAttemptTarget(null);}}/>
      <p id={hint}>{valid?"Ready to review current records.":"Select a campaign to review."}</p>
      <button aria-describedby={hint} disabled={busy||!valid} type="submit">{busy?"Loading…":"Review records"}</button>
    </form>
    <p role="status">{busy?"Loading read-only review…":error||(result?"Review loaded.":"")}</p>
    {result?.mode==="scheduler"&&<article className="campaign"><h3>Recorded scheduler state</h3><p>Campaign ID: <code>{result.report.campaign_id}</code></p>
      <p>Observed {time(result.report.at_utc)} · {result.report.campaign_paused?"Paused":"Resumed"} · {human(result.report.automation_mode)}</p>
      <dl><dt>Supervisor</dt><dd>{human(result.report.supervisor.state)}</dd><dt>Next rotation candidate</dt><dd>{result.report.next_campaign_id??"None"}</dd>
      <dt>Dispatch policy</dt><dd>{result.report.dispatch_policy_matches?"Matches (not launch approval)":result.report.dispatch_blockers.map(human).join(", ")}</dd>
      <dt>Schedule local time</dt><dd>{result.report.schedule.local_time??"Not available"}</dd>
      <dt>Recorded last dispatch</dt><dd>{time(result.report.schedule.last_dispatch)}</dd>
      <dt>Global reservations</dt><dd>{result.report.global_media_reservations} ({result.report.global_unlinked_media_reservations} without task links)</dd></dl>
      {result.report.supervisor.requires_stopped_confirmation&&<p>Recorded ownership requires stopped-worker review; process liveness is not verified.</p>}
      <p>CPU advisory: {result.report.cpu_admission_advisory.reasons.map(human).join(", ")||"No recorded blockers"}; GPU advisory: {result.report.gpu_admission_advisory.reasons.map(human).join(", ")||"No recorded blockers"}. Measurements unknown.</p>
      <h4>Campaign queue records</h4><dl>{Object.entries(result.report.campaign_queue_records).map(([k,n])=><div key={k}><dt>{human(k)}</dt><dd>{n}</dd></div>)}</dl>
      <p>Counts are not additive. Unlinked reservations may be active; expired leases do not authorize recovery.</p>
    </article>}
    {result?.mode==="calendar"&&<article className="campaign"><h3>Mock reservation review</h3><p>Campaign ID: <code>{result.report.campaign_id}</code></p>
      <p>Observed {time(result.report.as_of)} · {result.report.campaign_paused?"Paused":"Resumed"} · {result.report.total} reservations. {result.report.days_exceeding_current_limit} of {result.report.recorded_days} valid recorded days exceed the current limit of {result.report.daily_post_limit}.</p>
      <dl>{Object.entries(result.report.counts).map(([k,n])=><div key={k}><dt>{human(k)}</dt><dd>{n}</dd></div>)}</dl>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Mock reservations (scrollable)"><table><caption>Reservation and attempt records</caption><thead><tr><th scope="col">Scheduled time</th><th scope="col">Platform</th><th scope="col">Recorded state</th><th scope="col">Attempt</th><th scope="col">Blockers</th><th scope="col">Inspect records</th></tr></thead><tbody>
      {result.report.items.map((item,i)=>item.draft_id===null?<tr key={"invalid-"+i}><td colSpan={6}>Invalid record (details withheld)</td></tr>:<tr key={item.draft_id}><td>{item.local_time} ({item.timezone})</td><td>{item.platform}</td><td>{human(item.state)}</td><td>{item.attempt_count} · {item.last_attempt_state?human(item.last_attempt_state):"Not started"}{item.retry_at!==null?" · retry time "+time(item.retry_at):""}</td><td>{human(item.account_health)} {item.recorded_blockers.map(human).join(", ")}</td><td><button type="button" disabled={busy||!valid||!!draftTarget||!!attemptTarget} onClick={e=>selectDraft(item.draft_id,e.currentTarget)}>Inspect draft</button><button type="button" disabled={busy||!valid||!!draftTarget||!!attemptTarget} onClick={e=>selectAttempt(item.draft_id,e.currentTarget)}>Inspect attempts</button></td></tr>)}
      </tbody></table></div>
      <p>Counts for dates on this page: {result.report.daily_recorded_counts.map(d=>d.local_date+": "+d.reservations+(d.exceeds_current_limit?" (over limit)":"")).join("; ")||"None"}. Invalid records excluded.</p>
      <div className="toolbar"><button disabled={busy||!valid||result.report.page===0} onClick={()=>void load(result.report.page-1)}>Previous</button><span>Page {result.report.page+1}</span><button disabled={busy||!valid||result.report.page>=39||(result.report.page+1)*25>=result.report.total} onClick={()=>void load(result.report.page+1)}>Next</button></div>
      {draftTarget&&<div ref={focus.region} tabIndex={-1} role="group" aria-label="Selected calendar draft preview" className="inline-review-focus"><button type="button" onClick={()=>setDraftTarget(null)}>Close selected draft preview</button><MockDraftPanel key={draftTarget.campaign_id+":"+draftTarget.id} pinned={draftTarget}/></div>}
      {attemptTarget&&<div ref={focus.region} tabIndex={-1} role="group" aria-label="Selected calendar attempt history" className="inline-review-focus"><button type="button" onClick={()=>setAttemptTarget(null)}>Close attempt history</button><RecordedAttemptPanel key={JSON.stringify(attemptTarget)} reference={attemptTarget}/></div>}
      <p>Accepted fixture does not mean published. A retry window is not authorization; source and export bytes were not verified.</p>
    </article>}
  </section>;
}
