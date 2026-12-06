import {useEffect,useRef,useState} from "react";
import {readJournalInventory,readJournalReview,acknowledgeJournal} from "./backend";
import {beginJournalInventory,beginJournalReview,beginJournalAcknowledgement,settleJournalInventory,settleJournalReview,settleJournalAcknowledgement,journalEvidenceRows,journalWriteAvailable,beginJournalWrite,type JournalWriteClaim,type JournalView,type JournalKind,type JournalReview} from "./journalRecoveryContract";

import {expandedPairEvidenceRows,isPairJournalReview} from "./expandedJournalContract";
import {authoringJournalEvidenceRows,isAuthoringJournalReview} from "./sixKindJournalContract";

const kinds:JournalKind[]=["metadata","subtitle","draft","reservation","timeline","caption"];
const names:Record<JournalKind,string>={metadata:"Metadata revision",subtitle:"Translation revision",draft:"Mock draft",reservation:"Mock reservation",timeline:"Timeline revision",caption:"Caption revision"};
export function useJournalRecovery(){
  const [view,setView]=useState<JournalView>({state:"idle"});
  const current=useRef(view);
  const active=useRef<JournalWriteClaim|null>(null);
  const [writing,setWriting]=useState(false);
  const update=(next:JournalView)=>{current.current=next;setView(next);};
  function claim(kind:JournalKind){
    const owner=beginJournalWrite(current.current,active.current,kind);
    if(!owner)return null;
    active.current=owner;setWriting(true);update({state:"idle"});
    return owner;
  }
  function finish(owner:JournalWriteClaim){
    if(active.current!==owner)return;
    update({state:"idle"});active.current=null;setWriting(false);
  }
  return {view,current,active,writing,update,claim,finish,
    available:(kind:JournalKind)=>!writing&&journalWriteAvailable(view,kind)};
}
export type JournalRecoveryController=ReturnType<typeof useJournalRecovery>;

export function JournalRecoveryPanel({controller}:{controller:JournalRecoveryController}){
  const {view,current,active,writing,update}=controller;
  const [confirmed,setConfirmed]=useState<JournalReview|null>(null);
  const [notice,setNotice]=useState("");
  const heading=useRef<HTMLHeadingElement>(null);
  async function inventory(focus=true){
    if(active.current!==null)return;
    const operation=beginJournalInventory(current.current);
    if(!operation)return;
    setConfirmed(null);setNotice("");if(focus)heading.current?.focus();update(operation);
    try{const result=await readJournalInventory();update(settleJournalInventory(current.current,operation,result));}
    catch{update(settleJournalInventory(current.current,operation,null));}
  }
  useEffect(()=>{void inventory(false);},[]);
  async function review(kind:JournalKind){
    if(active.current!==null)return;
    const operation=beginJournalReview(current.current,kind);
    if(!operation)return;
    setConfirmed(null);setNotice("");heading.current?.focus();update(operation);
    try{const result=await readJournalReview(kind);update(settleJournalReview(current.current,operation,result));}
    catch{update(settleJournalReview(current.current,operation,null));}
  }
  async function acknowledge(owner:JournalReview){
    if(active.current!==null)return;
    const operation=beginJournalAcknowledgement(current.current,owner,confirmed===owner);
    if(!operation||operation.action!=="acknowledge")return;
    setConfirmed(null);setNotice("");heading.current?.focus();update(operation);
    try{
      const result=await acknowledgeJournal(operation.request);
      if(current.current!==operation)return;
      const next=settleJournalAcknowledgement(current.current,operation,result);
      update(next);
      if(next.state==="idle")setNotice("Acknowledgement recorded. Refresh journal inventory before any further review.");
      else setNotice("Acknowledgement result unverified. Refresh journal inventory; do not repeat the acknowledgement.");
    }catch{
      if(current.current!==operation)return;
      update(settleJournalAcknowledgement(current.current,operation,null));
      setNotice("Acknowledgement result unverified. Refresh journal inventory; do not repeat the acknowledgement.");
    }
  }
  const counts=view.state==="inventory"||view.state==="reviewed"?view.inventory:null;
  const reviewed=view.state==="reviewed"?view.review:null;
  const busy=writing||view.state==="loading";
  return <section className="panel" aria-labelledby="journal-recovery-heading">
    <h2 id="journal-recovery-heading" ref={heading} tabIndex={-1}>Persistent write recovery (development)</h2>
    <p>Recorded journal inventory covers six operation types. Timeline and caption slots support historical review; durable admission for their writers is not integrated. Confirmed desktop metadata, translation, mock draft and mock reservation writes retain a persistent intent, even when a verified receipt returns. The checked idle snapshot gates these four desktop writers; this is not complete startup clearance or permission to retry. After each write, refresh, review and explicitly acknowledge any unresolved intent, then refresh again before another write.</p>
    <button type="button" disabled={busy} onClick={()=>void inventory()}>Refresh journal inventory</button>
    <p role="status" aria-atomic="true">{(writing?"Local journaled write in progress; refresh after settlement.":notice)|| (busy?"Checking local journal…":view.state==="unavailable"?"Journal evidence unavailable or unverified. Refresh to inspect again.":counts?"Supported inventory observed.":"Journal inventory not checked.")}</p>
    {counts&&<div className="table-wrap" tabIndex={0} role="region" aria-label="Supported journal inventory"><table><caption>Unresolved recorded intents (six supported kinds)</caption><thead><tr><th scope="col">Operation</th><th scope="col">Unresolved</th><th scope="col">Review</th></tr></thead><tbody>{kinds.map(kind=><tr key={kind}><th scope="row">{names[kind]}</th><td>{counts[kind]}</td><td><button type="button" disabled={counts[kind]!==1||busy} onClick={()=>void review(kind)}>Review {names[kind].toLowerCase()}</button></td></tr>)}</tbody></table></div>}
    {reviewed&&<div>
      <h3>Recorded evidence: {names[reviewed.kind]}</h3>
      <dl>
        {(isAuthoringJournalReview(reviewed)?authoringJournalEvidenceRows(reviewed):isPairJournalReview(reviewed)?expandedPairEvidenceRows(reviewed):journalEvidenceRows(reviewed)).map(row=><div key={row.label}><dt>{row.label}</dt><dd style={{overflowWrap:"anywhere"}}>{row.digest?<code>{row.value}</code>:row.value}</dd></div>)}
      </dl>
      <p>Matching evidence does not verify the interrupted attempt; absence does not establish failure. Recorded candidate/export states and approval timestamps do not establish current eligibility. No source or export bytes are checked. Reviews expire after five minutes and changed evidence requires another review.</p>
      <label><input type="checkbox" checked={confirmed===reviewed} onChange={e=>setConfirmed(e.target.checked?reviewed:null)}/> I reviewed this exact historical evidence and understand acknowledgement only clears the journal intent.</label>
      <button type="button" disabled={confirmed!==reviewed||busy} onClick={()=>void acknowledge(reviewed)}>Acknowledge reviewed intent</button>
    </div>}
  </section>;
}
