import {useInlineFocus} from "./useInlineFocus";
import {canChangeAccount} from "./mockAccountContract";
import {useEffect,useRef,useState} from "react";
import {readMockAccounts,changeMockAccount,mockPlatforms,type MockPlatform,type MockAccount,type MockAccountChange} from "./backend";

const labels={youtube:"YouTube",instagram:"Instagram",facebook:"Facebook",tiktok:"TikTok",snapchat:"Snapchat"};
export function MockAccountsPanel(){
  const [accounts,setAccounts]=useState<MockAccount[]|null>(null);
  const [observed,setObserved]=useState<number|null>(null);
  const [platform,setPlatform]=useState<MockPlatform>("youtube");
  const [busy,setBusy]=useState(true);
  const [request,setRequest]=useState(0);
  const [notice,setNotice]=useState("");
  const [pending,setPending]=useState<MockAccountChange|null>(null);
  const lock=useRef(false);
  const reviewFocus=useInlineFocus(pending!==null);
  useEffect(()=>{
    let ignore=false;lock.current=true;setBusy(true);setAccounts(null);setObserved(null);
    readMockAccounts().then(v=>{if(!ignore){setAccounts(v.accounts);setObserved(v.as_of);}},()=>{if(!ignore)setNotice("Mock account inventory unavailable. Check Settings → Setup diagnostics for local database or backend issues, then refresh. Inspection does not initialize or upgrade a database.");})
      .finally(()=>{if(!ignore){lock.current=false;setBusy(false);}});
    return()=>{ignore=true;};
  },[request]);
  async function apply(){
    if(!pending||lock.current)return;
    lock.current=true;setBusy(true);setNotice("");
    try{await changeMockAccount(pending);setNotice("Simulation updated.");}
    catch{setNotice("Change could not be confirmed. Refreshing recorded state.");}
    finally{setPending(null);setRequest(n=>n+1);}
  }
  function choose(a:MockAccount,action:"authorize"|"refresh"|"disconnect"|"revoke"){
    if(lock.current||!accounts?.some(item=>item.id===a.id&&item.revision===a.revision)||!canChangeAccount(a,action))return;
    setPending({action,id:a.id,revision:a.revision,confirmed:true});
  }
  return <section className="panel"><h2 ref={reviewFocus.fallback} tabIndex={-1}>Simulated accounts</h2>
    <p>Offline test fixtures only. No real account, login, credentials, platform eligibility verification or live publishing. Authorization states and one-hour expiry are simulated.</p>
    <p role="status">{notice}</p>
    <div className="toolbar"><label>Platform <select value={platform} disabled={busy||!!pending} onChange={e=>setPlatform(e.target.value as MockPlatform)}>{mockPlatforms.map(p=><option key={p} value={p}>{labels[p]}</option>)}</select></label>
      <button disabled={busy||!!pending||accounts===null||accounts.length>=100} onClick={e=>{reviewFocus.remember(e.currentTarget);setPending({action:"create",platform,confirmed:true});}}>Create mock fixture</button>
      <button disabled={busy||!!pending} onClick={()=>{setNotice("");setBusy(true);setRequest(n=>n+1);}}>Refresh state</button></div>
    {pending&&<div ref={reviewFocus.region} tabIndex={-1} role="group" aria-label="Simulated account confirmation" className="inline-review-focus"><div className="campaign"><p>Confirm simulated {pending.action}. No real platform operation will occur.</p><button disabled={busy} onClick={()=>void apply()}>Confirm simulation</button><button disabled={busy} onClick={()=>setPending(null)}>Cancel</button></div></div>}
    {observed!==null&&!busy&&<p>Recorded state as of {new Date(observed*1000).toISOString()}. Refresh before relying on the snapshot.</p>}
    {busy?<p role="status">Loading…</p>:accounts===null?<p role="status">Inventory unavailable.</p>:accounts.length===0?<p role="status">No mock fixtures created.</p>:
      accounts.map(a=><article className="campaign" key={a.id}><h3>{labels[a.platform]} · fixture {a.id.slice(0,8)}</h3>
        <p>Simulated health: {a.health.replaceAll("_"," ")} · live publishing disabled</p>
        {a.health==="clock_regressed"&&<p>Recorded clock regression; refresh after correcting the local clock.</p>}
        {a.revision===1000000&&<p>Fixture revision limit reached; further changes unavailable.</p>}
        {a.expires_at!==null&&<p>Simulated expiry: {new Date(a.expires_at*1000).toLocaleString()}</p>}
        <div className="toolbar">
          {a.state==="disconnected"&&<button disabled={busy||!!pending||!canChangeAccount(a,"authorize")} onClick={e=>{reviewFocus.remember(e.currentTarget);choose(a,"authorize");}}>Simulate authorization</button>}
          {a.state==="authorized"&&<><button disabled={busy||!!pending||!canChangeAccount(a,"refresh")} onClick={e=>{reviewFocus.remember(e.currentTarget);choose(a,"refresh");}}>Simulate refresh</button><button disabled={busy||!!pending||!canChangeAccount(a,"disconnect")} onClick={e=>{reviewFocus.remember(e.currentTarget);choose(a,"disconnect");}}>Simulate disconnect</button></>}
          {a.state!=="revoked"&&<button disabled={busy||!!pending||!canChangeAccount(a,"revoke")} onClick={e=>{reviewFocus.remember(e.currentTarget);choose(a,"revoke");}}>Revoke fixture</button>}
        </div></article>)}
  </section>;
}
