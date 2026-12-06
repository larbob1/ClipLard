import {useState,useRef,useId} from "react";
import {prepareReservation} from "./backend";
import {makeReservationSelection,matchesReservationPlan,reservationConfirmationReady,type ReservationPlan} from "./reservationContract";
import type {DraftReviewIdentity} from "./draftReviewContract";
import type {ReservationController} from "./useReservationSession";
import {useInlineFocus} from "./useInlineFocus";

export function ReservationPanel({draft,controller,ready}:{draft:DraftReviewIdentity;controller:ReservationController;ready:boolean}){
  const [utc,setUtc]=useState("");
  const [zone,setZone]=useState("UTC");
  const [spacing,setSpacing]=useState("300");
  const [stored,setStored]=useState<ReservationPlan|null>(null);
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState("");
  const lock=useRef(false),hint=useId();
  const selection=makeReservationSelection(draft,utc,zone,spacing);
  const blocked=busy||controller.state.state!=="idle"||!ready;
  const plan=selection&&stored&&matchesReservationPlan(selection,draft,stored)&&ready?stored:null;
  const focus=useInlineFocus(plan!==null&&controller.state.state==="idle");
  function clear(){setStored(null);setConfirmed(false);setNotice("");}
  async function prepare(){
    if(lock.current||blocked||!selection)return;
    lock.current=true;setBusy(true);clear();
    try{setStored(await prepareReservation(draft,selection));}
    catch{setNotice("Preparation unavailable. Verify the draft, campaign pause state, account readiness, 30-day horizon, timezone, daily limit and existing calendar spacing or conflicts.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function reserve(){
    if(lock.current||!controller.writeAvailable||!selection||!plan||!reservationConfirmationReady(selection,draft,plan,confirmed,blocked))return;
    lock.current=true;setBusy(true);setConfirmed(false);
    try{if(!await controller.confirm(draft,selection,plan,true))setNotice("Journal clearance unavailable. Refresh inventory and prepare again.");}
    finally{setStored(null);lock.current=false;setBusy(false);}
  }
  return <section className="campaign"><h4 ref={focus.fallback} tabIndex={-1}>Prepare offline calendar reservation</h4>
    <p>Reserve a simulated calendar slot for this saved draft only. The UTC date/time is the exact instant; the named timezone determines calendar day and displayed local time. No automatic dispatch or upload.</p>
    {!controller.writeAvailable&&controller.state.state==="idle"&&<p>Refresh Persistent write recovery and review any unresolved reservation intent before confirming.</p>}
    {!ready&&<p>Reload the offline draft preview after resolving local mock blockers before preparing a reservation.</p>}
    {controller.state.state!=="idle"&&<p>Review the application-level reservation session before preparing another slot.</p>}
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void prepare();}}>
      <label>Scheduled date and time (UTC)<input type="datetime-local" required step={1} value={utc} disabled={blocked} aria-describedby={hint} onChange={e=>{setUtc(e.target.value);clear();}}/></label>
      <label>Calendar timezone (IANA name or UTC)<input required maxLength={100} value={zone} disabled={blocked} aria-describedby={hint} onChange={e=>{setZone(e.target.value);clear();}}/></label>
      <label>Minimum spacing (seconds, 60–86400)<input required inputMode="numeric" pattern="[0-9]+" maxLength={5} value={spacing} disabled={blocked} aria-describedby={hint} onChange={e=>{setSpacing(e.target.value);clear();}}/></label>
      <p id={hint}>{selection?"Selected UTC instant: "+new Date(selection.scheduled_at*1000).toISOString()+". The backend checks the next 30 days and existing calendar policy.":"Enter a valid UTC date/time, named timezone and whole-number spacing."} The first reservation fixes calendar timezone and spacing.</p>
      <button type="submit" disabled={blocked||!selection} onClick={e=>focus.remember(e.currentTarget)}>{busy?"Checking…":"Prepare read-only reservation"}</button>
    </form>
    <p role="status">{busy?"Checking local reservation state…":notice||(plan?"Read-only reservation plan loaded.":"")}</p>
    {plan&&selection&&controller.state.state==="idle"&&<div ref={focus.region} tabIndex={-1} role="group" aria-label="Exact reservation confirmation" className="inline-review-focus">
      <h5>Review exact simulated reservation</h5>
      <dl><dt>Draft</dt><dd><code>{plan.draft_id}</code></dd><dt>Fixture account</dt><dd><code>{plan.account_id}</code> · {plan.platform} · revision {plan.account_revision}</dd>
      <dt>UTC instant</dt><dd>{new Date(plan.scheduled_at*1000).toISOString()}</dd><dt>Calendar local time</dt><dd>{plan.local_time} ({plan.timezone})</dd>
      <dt>Minimum spacing</dt><dd>{plan.spacing_seconds} seconds</dd><dt>Recorded slots on selected local day</dt><dd>{plan.daily_recorded_count} of {plan.daily_post_limit} (after reservation: {plan.daily_recorded_count+1})</dd>
      <dt>Recorded campaign calendar slots</dt><dd>{plan.calendar_count}</dd><dt>Plan SHA-256</dt><dd><code>{plan.plan_sha256}</code></dd></dl>
      <p>Preparation does not write a reservation. Confirmation repeats the draft, account, provenance, calendar and policy checks. Local eligibility is not publication permission.</p>
      <label><input type="checkbox" checked={confirmed} disabled={blocked} onChange={e=>setConfirmed(e.target.checked)}/>I reviewed this exact date, timezone, account and pacing plan and confirm one local simulated reservation.</label>
      <div className="toolbar"><button type="button" disabled={!controller.writeAvailable||!reservationConfirmationReady(selection,draft,plan,confirmed,blocked)} onClick={()=>void reserve()}>Confirm local reservation</button><button type="button" disabled={blocked} onClick={clear}>Cancel preparation</button></div>
    </div>}
  </section>;
}

export function ReservationSessionPanel({controller,onCalendar,onDismissed}:{controller:ReservationController;onCalendar:()=>void;onDismissed:()=>void}){
  const state=controller.state;
  const [ack,setAck]=useState(false);
  if(state.state==="idle")return null;
  const r=state.reference;
  const recovery=controller.recovery,checking=recovery.state==="checking";
  const result=state.state==="uncertain"&&recovery.state==="observed"&&recovery.owner===state?recovery.result:null;
  return <section className="panel" aria-label="Offline reservation session">
    <h2>{state.state==="pending"?"Pending local reservation":state.state==="uncertain"?"Unverified reservation result":"Saved local simulated reservation"}</h2>
    <p role="status">{state.state==="pending"?"Awaiting confirmed local reservation result.":state.state==="uncertain"?"A reservation may already exist. Inspect recorded calendar slots before any new attempt.":"Exact reservation receipt verified. No dispatch performed."}</p>
    <p>Campaign: <code>{r.campaign_id}</code> · draft: <code>{r.draft_id}</code> · account: <code>{r.account_id}</code></p>
    <p>UTC: {new Date(r.scheduled_at*1000).toISOString()} · calendar local time: {r.local_time} ({r.timezone}) · spacing: {r.spacing_seconds} seconds</p>
    <p>Plan SHA-256: <code>{r.plan_sha256}</code></p>
    <p>This session record survives workspace navigation and status refresh, not application restart. No automatic retry or publication.</p>
    {state.state!=="pending"&&<button type="button" onClick={onCalendar}>Open calendar review</button>}
    {state.state!=="pending"&&<p>Session dismissal does not clear the persistent journal. Refresh its inventory, review and explicitly acknowledge any unresolved reservation intent, then refresh again.</p>}
    {state.state==="uncertain"&&<>
      <p>Compare the stored slot against the prepared draft, provenance and calendar selection. Missing or unavailable data is not proof that the write failed. The backend prevents duplicate reservations for a draft.</p>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.checkRecovery();}}>{checking?"Checking recorded reservation…":"Check exact recorded reservation"}</button>
      <p role="status">{checking?"Reading stored draft and slot identity…":recovery.state==="unavailable"?"Recovery unavailable. Retry only the read-only inspection; this session remains protected.":result?.state==="matching"?"Matching recorded reservation exists; reservation attempt not verified.":result?.state==="conflicting"?"A different valid reservation exists for this draft.":result?.state==="absent"?"No slot observed in the snapshot; not proof of failure.":""}</p>
      {result?.record&&<div className="campaign"><h3>Recorded reservation</h3>
        <p>Fixture: {result.record.platform} · <code>{result.record.slot.account_id}</code></p>
        <p>UTC: {new Date(result.record.slot.scheduled_at*1000).toISOString()} · local: {result.record.slot.local_time} ({result.record.slot.timezone})</p>
        <p>Spacing: {result.record.slot.spacing_seconds} seconds · recorded creation: {new Date(result.record.slot.created_at*1000).toISOString()}</p>
        <p>Draft SHA-256: <code>{result.record.draft_sha256}</code></p><p>Provenance SHA-256: <code>{result.record.export_provenance_sha256}</code></p>
        <p>Historical record only. Media, account readiness and attempt history were not checked.</p>
      </div>}
      <label><input type="checkbox" checked={ack} disabled={checking||!result} onChange={e=>setAck(e.target.checked)}/>I reviewed recorded calendar state and understand the creation result remains uncertain.</label>
    </>}
    {state.state!=="pending"&&<button type="button" disabled={checking||(state.state==="uncertain"&&(!ack||!result))} onClick={()=>{if(controller.reset(state.state==="uncertain"&&ack)){setAck(false);onDismissed();}}}>{state.state==="uncertain"?"Acknowledge and reset reservation session":"Dismiss verified reservation receipt"}</button>}
  </section>;
}
