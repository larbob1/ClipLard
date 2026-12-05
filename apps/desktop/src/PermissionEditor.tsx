import {useState,useId,type FormEvent} from "react";
import type {PermissionDetail} from "./backend";

export function PermissionEditor({detail,busy,onSave,onCancel}:{
  detail:PermissionDetail;busy:boolean;onSave:(action:"record"|"revoke",evidence:string,expiresAt:number|null)=>void;onCancel:()=>void;
}){
  const [action,setAction]=useState<"record"|"revoke">(detail.globally_revoked?"revoke":"record");
  const [evidence,setEvidence]=useState("");
  const [expiry,setExpiry]=useState("");
  const [confirmed,setConfirmed]=useState(false);
  const expires=expiry?Math.floor(new Date(expiry).getTime()/1000):null;
  const hintId=useId();
  const expiryInvalid=expires!==null&&(!Number.isSafeInteger(expires)||expires<=Date.now()/1000);
  const evidenceInvalid=!evidence.trim();
  const summary=detail.review_summary;
  const recordState=detail.globally_revoked||detail.revoked?"Revoked":!detail.permission_exists||detail.recorded_at===null||detail.recorded_at>summary.observed_at?"Unverified":detail.expires_at!==null&&detail.expires_at<=summary.observed_at?"Expired":detail.expires_at!==null&&detail.expires_at<=summary.observed_at+30*86400?"Expires within 30 days":"Recorded (not byte-verified)";
  const valid=action==="record"?!detail.globally_revoked&&!!evidence.trim()&&(expires===null||Number.isSafeInteger(expires)&&expires>Date.now()/1000):
    detail.permission_exists&&!detail.revoked;
  function submit(e:FormEvent){e.preventDefault();if(confirmed&&valid&&!busy)onSave(action,evidence,expires);}
  return <form className="campaign campaign-editor" aria-busy={busy} onSubmit={submit}>
    <h3>Local processing permission</h3>
    <p className="transcript-excerpt">{detail.path}</p>
    <p>{detail.permission_exists?(detail.revoked?"Record revoked":"Existing permission record"):"No permission record"} · {detail.globally_revoked?"Source globally revoked":"Not globally revoked"}</p>
    {detail.expires_at!==null&&<p>Recorded expiration: {new Date(detail.expires_at*1000).toLocaleString()}</p>}
    <p>Record status at review: {recordState}. No current file-byte check was performed.</p>
    <details><summary>Campaign permission warnings (30 days)</summary>
      <p>{summary.campaign_total} registered source records · {summary.campaign_counts.expiring} expiring · {summary.campaign_counts.expired} expired · {summary.campaign_counts.revoked} revoked · {summary.campaign_counts.unverified} unverified · {summary.campaign_counts.recorded} other recorded.</p>
      <p>Counts are stored-record status at {new Date(summary.observed_at*1000).toLocaleString()}, not proof of ownership or eligibility.</p>
    </details>
    <details open={action==="revoke"}><summary>Related records affected by a permission change</summary>
      <p>{summary.transcripts} transcripts · {summary.candidates} candidates · {summary.exports} export records · {summary.media_tasks} related media tasks ({summary.queued_tasks} queued, {summary.running_tasks} recorded running).</p>
      {summary.unclassified_malformed_tasks>0&&<p>{summary.unclassified_malformed_tasks} malformed campaign task records could not be classified by source.</p>}
      <p>Historical counts only, not a deletion or cancellation plan. Other worker types and downstream records are not enumerated. Revocation does not remove exports or immediately stop workers.</p>
    </details>
    <label>Action<select value={action} disabled={busy} onChange={e=>{setAction(e.target.value as "record"|"revoke");setConfirmed(false);}}>
      <option value="record" disabled={detail.globally_revoked}>Record / renew permission</option>
      <option value="revoke" disabled={!detail.permission_exists||detail.revoked}>Revoke record</option></select></label>
    {action==="record"&&<>
      <label>Documented permission reference (local only)<input required aria-invalid={evidenceInvalid} aria-describedby={hintId} maxLength={2000} value={evidence} onChange={e=>{setEvidence(e.target.value);setConfirmed(false);}} disabled={busy}/></label>
      <label>Expiration (optional, local time)<input type="datetime-local" aria-invalid={expiryInvalid} aria-describedby={hintId} value={expiry} onChange={e=>{setExpiry(e.target.value);setConfirmed(false);}} disabled={busy}/></label>
      <p>Record only when you own the necessary rights or have documented permission for this exact file. Discovery alone is not permission. Renewing a record can invalidate older transcript and task provenance.</p>
    </>}
    <label className="permission-confirm"><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/>
      {action==="record"?"I reviewed the exact file and documented authorization for local processing.":"I confirm revocation of this campaign's local processing permission."}</label>
    <p>No publication permission is granted. Revocation does not delete files or stop an already running process immediately.</p>
    <p id={hintId}>{!valid?(action==="record"?(detail.globally_revoked?"This source is globally revoked.":evidenceInvalid?"Enter a documented permission reference.":"Choose a future expiration or leave it blank."):"No active permission record is available to revoke."):!confirmed?"Review and check the confirmation above.":"Permission change is ready for confirmation."}</p>
    <div className="toolbar"><button type="submit" disabled={busy||!confirmed||!valid}>Confirm {action}</button><button type="button" disabled={busy} onClick={onCancel}>Back</button></div>
  </form>;
}
