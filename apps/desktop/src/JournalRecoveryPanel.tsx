import {useRef,useState} from "react";
import {readJournalInventory,readJournalReview,acknowledgeJournal} from "./backend";
import {beginJournalInventory,beginJournalReview,beginJournalAcknowledgement,settleJournalInventory,settleJournalReview,settleJournalAcknowledgement,type JournalView,type JournalKind,type JournalReview} from "./journalRecoveryContract";

const kinds:JournalKind[]=["metadata","subtitle"];
const names:Record<JournalKind,string>={metadata:"Metadata revision",subtitle:"Translation revision"};
const timestamp=(n:number)=>new Date(n*1000).toISOString();
export function JournalRecoveryPanel(){
  const [view,setView]=useState<JournalView>({state:"idle"});
  const current=useRef(view);
  const [confirmed,setConfirmed]=useState<JournalReview|null>(null);
  const [notice,setNotice]=useState("");
  const heading=useRef<HTMLHeadingElement>(null);
  const update=(next:JournalView)=>{current.current=next;setView(next);};
  async function inventory(){
    const operation=beginJournalInventory(current.current);
    if(!operation)return;
    setConfirmed(null);setNotice("");heading.current?.focus();update(operation);
    try{const result=await readJournalInventory();update(settleJournalInventory(current.current,operation,result));}
    catch{update(settleJournalInventory(current.current,operation,null));}
  }
  async function review(kind:JournalKind){
    const operation=beginJournalReview(current.current,kind);
    if(!operation)return;
    setConfirmed(null);setNotice("");heading.current?.focus();update(operation);
    try{const result=await readJournalReview(kind);update(settleJournalReview(current.current,operation,result));}
    catch{update(settleJournalReview(current.current,operation,null));}
  }
  async function acknowledge(owner:JournalReview){
    const operation=beginJournalAcknowledgement(current.current,owner,confirmed===owner);
    if(!operation||operation.action!=="acknowledge")return;
    setConfirmed(null);setNotice("");heading.current?.focus();update(operation);
    try{
      const result=await acknowledgeJournal(operation.request);
      if(current.current!==operation)return;
      const next=settleJournalAcknowledgement(current.current,operation,result);
      update(next);
      if(next.state==="idle")setNotice("Acknowledgement recorded. Refresh journal inventory before any further review.");
    }catch{
      if(current.current!==operation)return;
      update(settleJournalAcknowledgement(current.current,operation,null));
      setNotice("Acknowledgement result unverified. Refresh journal inventory; do not repeat the acknowledgement.");
    }
  }
  const counts=view.state==="inventory"||view.state==="reviewed"?view.inventory:null;
  const reviewed=view.state==="reviewed"?view.review:null;
  const busy=view.state==="loading";
  return <section className="panel" aria-labelledby="journal-recovery-heading">
    <h2 id="journal-recovery-heading" ref={heading} tabIndex={-1}>Persistent write recovery (development)</h2>
    <p>Recorded journal inventory covers metadata and translation revisions only. Other operation kinds and production write admission are not yet integrated. This is not a startup clearance or permission to retry.</p>
    <button type="button" disabled={busy} onClick={()=>void inventory()}>Refresh journal inventory</button>
    <p role="status" aria-atomic="true">{notice|| (busy?"Checking local journal…":view.state==="unavailable"?"Journal evidence unavailable or unverified. Refresh to inspect again.":counts?"Supported inventory observed.":"Journal inventory not checked.")}</p>
    {counts&&<div className="table-wrap" tabIndex={0} role="region" aria-label="Supported journal inventory"><table><caption>Unresolved recorded intents (two supported kinds)</caption><thead><tr><th scope="col">Operation</th><th scope="col">Unresolved</th><th scope="col">Review</th></tr></thead><tbody>{kinds.map(kind=><tr key={kind}><th scope="row">{names[kind]}</th><td>{counts[kind]}</td><td><button type="button" disabled={counts[kind]!==1||busy} onClick={()=>void review(kind)}>Review {names[kind].toLowerCase()}</button></td></tr>)}</tbody></table></div>}
    {reviewed&&<div>
      <h3>Recorded evidence: {names[reviewed.kind]}</h3>
      <dl>
        <dt>Campaign</dt><dd><code>{reviewed.observation.reference.campaign_id}</code></dd>
        <dt>Scope</dt><dd>{"candidate_id" in reviewed.observation.reference?reviewed.observation.reference.candidate_id+" / "+reviewed.observation.reference.platform:reviewed.observation.reference.clip_id+" / "+reviewed.observation.reference.target_language}</dd>
        <dt>Operation / revision</dt><dd>{reviewed.observation.reference.mode} / {reviewed.observation.reference.revision}</dd>
        <dt>Expected digest</dt><dd><code>{reviewed.observation.reference.sha256}</code></dd>
        <dt>Journal phase</dt><dd>{reviewed.phase}</dd>
        <dt>Admitted / observed UTC</dt><dd>{timestamp(reviewed.admitted_at)} / {timestamp(reviewed.observation.observed_at)}</dd>
        <dt>Historical result</dt><dd>{reviewed.observation.status} / {reviewed.observation.approval_status.replaceAll("_"," ")}</dd>
        <dt>Recorded target</dt><dd>{reviewed.observation.target?<>{reviewed.observation.target.revision} / <code>{reviewed.observation.target.sha256}</code></>:"Not recorded"}</dd>
        <dt>Recorded latest head</dt><dd>{reviewed.observation.head?<>{reviewed.observation.head.revision} / <code>{reviewed.observation.head.sha256}</code></>:"Not recorded"}</dd>
      </dl>
      <p>Matching evidence does not verify the interrupted attempt; absence does not establish failure. No current source or eligibility checks are performed. Reviews expire after five minutes and changed evidence requires another review.</p>
      <label><input type="checkbox" checked={confirmed===reviewed} onChange={e=>setConfirmed(e.target.checked?reviewed:null)}/> I reviewed this exact historical evidence and understand acknowledgement only clears the journal intent.</label>
      <button type="button" disabled={confirmed!==reviewed||busy} onClick={()=>void acknowledge(reviewed)}>Acknowledge reviewed intent</button>
    </div>}
  </section>;
}
