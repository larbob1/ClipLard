import {useRef,useState} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readLearningInventory,prepareLearningProposal,reviewLearningChange} from "./backend";
import type {LearningWriteController} from "./useLearningWriteSession";
import {validLearningInventoryRequest,visibleLearningInventory,learningPageNavigation,LEARNING_FIXTURES,validLearningFixture,learningProposalSelection,matchesLearningProposal,visibleLearningProposal,learningProposalReviewStatus,learningResetSelection,matchesLearningChangeBaseline,learningConfirmedApply,learningConfirmedReset,type LearningChangeResult,type LearningWriteRequest,type LearningReviewedChange,type LearningFixtureId,type LearningProposal,type LearningInventory} from "./learningInventoryContract";

const fixtureLabels:Record<LearningFixtureId,string>={
  semantic_gain_v1:"Semantic improvement (toy data)",
  heuristic_gain_v1:"Heuristic improvement (toy data)",
  flat_scores_v1:"No training gain (toy data)",
  holdout_conflict_v1:"Holdout conflict (toy data)",
  insufficient_samples_v1:"Insufficient samples (toy data)"
};
function ProposalReview({proposal}:{proposal:LearningProposal}){
  const p=proposal.evidence.report;
  return <div className="campaign">
    <h4>Verified synthetic evaluation — revision {proposal.revision}</h4>
    <p role="status">{learningProposalReviewStatus(proposal)}</p>
    <dl>
      <dt>Scenario</dt><dd>{fixtureLabels[proposal.selection.fixture_id]}</dd>
      <dt>Current recorded weights</dt><dd>{proposal.heuristic}% heuristic / {proposal.semantic}% semantic</dd>
      <dt>Evaluated candidate</dt><dd>{p.evaluated_semantic===null?"None":(100-p.evaluated_semantic)+"% heuristic / "+p.evaluated_semantic+"% semantic"}</dd>
      <dt>Recommended weights</dt><dd>{p.proposed_semantic===null?"None":(100-p.proposed_semantic)+"% heuristic / "+p.proposed_semantic+"% semantic"}</dd>
      <dt>Minimum mean squared gain</dt><dd>{p.minimum_mean_squared_gain.toLocaleString()} squared basis points per fixture observation</dd>
    </dl>
    <div className="table-wrap" role="region" aria-label="Synthetic training and holdout losses" tabIndex={0}><table>
      <caption>Exact integer summed squared error in basis-point units; lower is better. Gain per observation is the difference divided by the partition count.</caption>
      <thead><tr><th scope="col">Partition</th><th scope="col">Synthetic observations</th><th scope="col">Baseline sum</th><th scope="col">Candidate sum</th><th scope="col">Mean gain</th></tr></thead>
      <tbody>{[{name:"Training",count:p.training_count,loss:p.training_loss},{name:"Holdout",count:p.holdout_count,loss:p.holdout_loss}].map(row=><tr key={row.name}>
        <th scope="row">{row.name}</th><td>{row.count}</td><td>{row.loss?.baseline_sum.toLocaleString()??"Not evaluated"}</td><td>{row.loss?.candidate_sum.toLocaleString()??"Not evaluated"}</td><td>{row.loss?((row.loss.baseline_sum-row.loss.candidate_sum)/row.count).toLocaleString():"Not evaluated"}</td>
      </tr>)}</tbody>
    </table></div>
    <p>Only training selects the bounded five-point candidate. Holdout may reject it, not choose another candidate. These are deterministic toy observations, not a significance test or a forecast of real performance.</p>
    <dl><dt>Observed UTC</dt><dd>{new Date(proposal.observed_at*1000).toISOString()}</dd>
      <dt>Fixture SHA-256</dt><dd><code style={{overflowWrap:"anywhere"}}>{proposal.evidence.fixture_sha256}</code></dd>
      <dt>Evidence SHA-256</dt><dd><code style={{overflowWrap:"anywhere"}}>{proposal.evidence_sha256}</code></dd>
      <dt>Proposal SHA-256</dt><dd><code style={{overflowWrap:"anywhere"}}>{proposal.proposal_sha256}</code></dd>
    </dl>
    <p>Fixture generation, losses and all three digests were independently checked in the frontend. No preference revision has been written. A separate explicit confirmation is required to append a synthetic preference revision.</p>
  </div>;
}
export function LearningInventoryPanel({source,controller,onWriteStart}:{source:CampaignReviewSource;controller:LearningWriteController;onWriteStart:()=>void}){
  const [campaign,setCampaign]=useState(""),[page,setPage]=useState(0),[inventory,setInventory]=useState<LearningInventory|null>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  const [fixture,setFixture]=useState<LearningFixtureId>("semantic_gain_v1"),[proposal,setProposal]=useState<LearningProposal|null>(null),[proposalError,setProposalError]=useState("");
  const [resetPlan,setResetPlan]=useState<LearningChangeResult|null>(null),[applyAck,setApplyAck]=useState(false),[resetAck,setResetAck]=useState(false);
  function clearProposal(){setProposal(null);setProposalError("");setApplyAck(false);setResetPlan(null);setResetAck(false);}
  const available=campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign;
  const blocked=busy||source.loading||controller.state.state!=="idle";
  const request={campaign_id:campaign,page};
  const selected=visibleLearningInventory(inventory,request,available&&!busy);
  const nav=learningPageNavigation(selected);
  const proposalRequest=learningProposalSelection(selected,fixture);
  const reviewed=visibleLearningProposal(proposal,selected,fixture,!blocked);
  const writeBaseline=selected?.selection.page===0&&!blocked?selected:null;
  const resetRequest=learningResetSelection(writeBaseline);
  const reviewedReset=resetPlan&&writeBaseline&&matchesLearningChangeBaseline(resetPlan,writeBaseline)?resetPlan:null;
  const applyRequest=learningConfirmedApply(reviewed,writeBaseline,fixture,applyAck);
  const confirmedReset=learningConfirmedReset(reviewedReset,writeBaseline,resetAck);
  function changeScope(id:string){
    if(lock.current||blocked)return;
    clearProposal();setCampaign(id);setPage(0);setInventory(null);setError("");
  }
  async function load(nextPage:number){
    const r={campaign_id:campaign,page:nextPage};
    if(lock.current||blocked||!available||!validLearningInventoryRequest(r))return;
    lock.current=true;setBusy(true);clearProposal();setInventory(null);setError("");setPage(nextPage);
    try{setInventory(await readLearningInventory(r));}
    catch{setError("Learning inventory unavailable. Check the selected campaign and recorded history integrity.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function reviewProposal(){
    if(lock.current||blocked||!available||!selected||!proposalRequest)return;
    lock.current=true;setBusy(true);clearProposal();setError("");
    try{
      const result=await prepareLearningProposal(proposalRequest);
      if(!matchesLearningProposal(result,selected,fixture))throw Error("Learning baseline changed");
      setProposal(result);
    }catch{
      setInventory(null);
      setProposalError("Proposal unavailable or recorded preferences changed. Reload learning history before reviewing again.");
    }finally{lock.current=false;setBusy(false);}
  }
  async function prepareReset(){
    if(lock.current||blocked||!writeBaseline||!resetRequest)return;
    lock.current=true;setBusy(true);clearProposal();setError("");
    try{
      const result=await reviewLearningChange(resetRequest);
      if(!matchesLearningChangeBaseline(result,writeBaseline)||result.revision_written)throw Error("Learning baseline changed");
      setResetPlan(result);
    }catch{setInventory(null);setProposalError("Reset preparation unavailable. Reload learning history.");}
    finally{lock.current=false;setBusy(false);}
  }
  async function submitChange(r:LearningWriteRequest,review:LearningReviewedChange){
    if(lock.current||blocked||!writeBaseline)return;
    lock.current=true;onWriteStart();setBusy(true);clearProposal();setInventory(null);
    try{await controller.submit(r,review,writeBaseline);}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Synthetic learning preferences">
    <h2>Synthetic learning preferences</h2>
    <p>Inspect campaign-specific recorded ranking weights and history. These weights belong to the offline synthetic evaluation system only. They do not affect production clip rankings, train a model or use live analytics.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void load(0);}}>
      <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={changeScope}/>
      <button type="submit" disabled={blocked||!available}>Load or refresh learning history</button>
    </form>
    <p role="status">{busy?"Checking synthetic learning records…":error||proposalError||(selected?selected.total.toLocaleString()+" recorded revisions.":"Select a campaign and load its learning history.")}</p>
    {selected&&<div className="campaign">
      <h3>Current recorded weights — revision {selected.revision}</h3>
      <dl><dt>Heuristic weight</dt><dd>{selected.heuristic}%</dd><dt>Semantic weight</dt><dd>{selected.semantic}%</dd><dt>Default weights</dt><dd>60% heuristic / 40% semantic</dd></dl>
      <p>Observed {new Date(selected.observed_at*1000).toISOString()} · Page {selected.selection.page+1} · {selected.total} revisions.</p>
      <p>Each page is a separate recorded snapshot. Evidence digests identify recorded evidence; the desktop does not receive the raw evidence or independently rerun training.</p>
      {selected.items.length?<div className="table-wrap" role="region" aria-label="Recorded learning revision history" tabIndex={0}><table>
        <caption>Recorded synthetic learning revisions, newest first</caption>
        <thead><tr><th scope="col">Revision</th><th scope="col">Action</th><th scope="col">Heuristic</th><th scope="col">Semantic</th><th scope="col">Created UTC</th><th scope="col">Evidence SHA-256</th></tr></thead>
        <tbody>{selected.items.map(item=><tr key={item.revision}><th scope="row">{item.revision}</th><td>{item.action==="apply"?"Reviewed proposal applied":"Reset to defaults"}</td><td>{item.heuristic}%</td><td>{item.semantic}%</td><td>{new Date(item.created_at*1000).toISOString()}</td><td><code style={{overflowWrap:"anywhere"}}>{item.evidence_sha256}</code></td></tr>)}</tbody>
      </table></div>:<p>{selected.total===0?"No recorded revisions; default weights remain in effect for synthetic evaluation.":"No recorded revisions on this page."}</p>}
      <div className="toolbar" role="group" aria-label="Learning history pagination">
        <button type="button" disabled={blocked||!nav.previous} onClick={()=>void load(selected.selection.page-1)}>Previous revisions</button>
        <button type="button" disabled={blocked||!nav.next} onClick={()=>void load(selected.selection.page+1)}>Next revisions</button>
        <button type="button" disabled={blocked} onClick={()=>void load(selected.selection.page)}>Refresh current page</button>
      </div>
    </div>}
    {selected&&<section className="campaign" aria-label="Synthetic learning proposal review">
      <h3>Review a synthetic proposal</h3>
      <p>Select a fixed built-in scenario. This evaluates the exact current recorded baseline; it does not train a model, use live analytics or apply changes.</p>
      <label>Evaluation scenario<select value={fixture} disabled={blocked} onChange={e=>{if(lock.current||blocked||!validLearningFixture(e.target.value))return;clearProposal();setFixture(e.target.value);}}>
        {LEARNING_FIXTURES.map(id=><option key={id} value={id}>{fixtureLabels[id]}</option>)}
      </select></label>
      <button type="button" disabled={blocked||!proposalRequest} onClick={()=>void reviewProposal()}>Evaluate synthetic scenario (read only)</button>
      {reviewed?<><ProposalReview proposal={reviewed}/>
        {reviewed.can_review_apply&&writeBaseline&&<div className="campaign">
          <label><input type="checkbox" checked={applyAck} disabled={blocked} onChange={e=>setApplyAck(e.target.checked)}/>I reviewed these exact synthetic weights and confirm appending revision {reviewed.revision+1}.</label>
          <button type="button" disabled={blocked||!applyRequest} onClick={()=>{if(applyRequest)void submitChange(applyRequest,{mode:"apply",proposal:reviewed});}}>Confirm synthetic preference change</button>
        </div>}
      </>:<p>No verified proposal selected.</p>}
    </section>}
    {selected&&<section className="campaign" aria-label="Synthetic learning reset">
      <h3>Reset synthetic preferences</h3>
      <p>Reset appends a new revision with 60% heuristic / 40% semantic weights; existing history is preserved. Load the first history page before any write.</p>
      <button type="button" disabled={blocked||!resetRequest} onClick={()=>void prepareReset()}>Prepare reset (read only)</button>
      {reviewedReset&&<div className="campaign">
        <p>Revision {reviewedReset.plan.expected_revision} → {reviewedReset.plan.next_revision}; semantic {reviewedReset.plan.expected_semantic}% → {reviewedReset.plan.next_semantic}%.</p>
        <p>Reset plan SHA-256: <code style={{overflowWrap:"anywhere"}}>{reviewedReset.plan.plan_sha256}</code></p>
        <label><input type="checkbox" checked={resetAck} disabled={blocked} onChange={e=>setResetAck(e.target.checked)}/>I reviewed this exact reset and confirm appending the default weights.</label>
        <button type="button" disabled={blocked||!confirmedReset} onClick={()=>{if(confirmedReset)void submitChange(confirmedReset,{mode:"reset",prepared:reviewedReset});}}>Confirm synthetic preference reset</button>
      </div>}
    </section>}
    <p>Confirmed revisions affect synthetic evaluation only. No production ranking changes, model training or publishing.</p>
  </section>;
}

export function LearningWriteSessionPanel({controller,onLocalAI,onDismissed}:{controller:LearningWriteController;onLocalAI:()=>void;onDismissed:()=>void}){
  const [ack,setAck]=useState(false),s=controller.state,check=controller.recovery;
  const checking=check.state==="checking";
  if(s.state==="idle")return null;
  const r=s.reference;
  return <section className="panel" aria-label="Synthetic learning write session">
    <h2>Synthetic preference change — {s.state==="verified"?"receipt verified":s.state}</h2>
    <p>Campaign <code>{r.campaign_id}</code> · expected revision {r.revision} · {r.action} · {100-r.semantic}% heuristic / {r.semantic}% semantic.</p>
    <p>Evidence SHA-256: <code style={{overflowWrap:"anywhere"}}>{r.evidence_sha256}</code></p>
    <p>Reviewed proposal or reset plan SHA-256: <code style={{overflowWrap:"anywhere"}}>{r.review_sha256}</code></p>
    <p role="status">{s.state==="pending"?"Waiting for the exact synthetic revision receipt.":s.state==="verified"?"Receipt matches the exact reviewed synthetic change.":"The revision may already exist. Do not retry. Inspect recorded history before acknowledging the uncertain operation."}</p>
    {s.state==="verified"&&<><p>Observed {new Date(s.receipt.observed_at*1000).toISOString()}.</p>
      <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the exact revision receipt.</label>
      <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Dismiss receipt and require fresh history</button></>}
    {s.state==="uncertain"&&<>
      <button type="button" disabled={checking} onClick={()=>{setAck(false);void controller.inspect();}}>{checking?"Inspecting recorded history…":"Inspect exact historical revision (read only)"}</button>
      <p role="status">{checking?"Reading recorded synthetic preferences…":check.state==="unavailable"?"History inspection unavailable. No outcome inferred.":check.state==="observed"?check.observation.status==="matching"?"Observed historical revision matches the expected record.":check.observation.status==="conflicting"?"Observed historical revision conflicts with the expected record.":"The expected revision was absent at inspection.":""}</p>
      {check.state==="observed"&&<>
        <p>Observed {new Date(check.observation.observed_at*1000).toISOString()} · {check.observation.status} · previous reference {check.observation.previous_matches?"matches":"differs"}.</p>
        <dl>{[{label:"Target revision",item:check.observation.target},{label:"Previous revision",item:check.observation.previous},{label:"Current head",item:check.observation.head}].map(({label,item})=><div key={label}><dt>{label}</dt><dd>{item?<>Revision {item.revision} · {item.action} · {item.heuristic}% heuristic / {item.semantic}% semantic · {new Date(item.created_at*1000).toISOString()}<div><code style={{overflowWrap:"anywhere"}}>{item.evidence_sha256}</code></div></>:"None recorded"}</dd></div>)}</dl>
        <p>The reviewed proposal or reset digest was not stored as a write-attribution token. A match does not prove which operation created the record; absence does not prove failure.</p>
        <label><input type="checkbox" checked={ack} onChange={e=>setAck(e.target.checked)}/>I reviewed the historical observation and understand the original write remains uncertain.</label>
        <button type="button" disabled={!ack} onClick={()=>{if(controller.dismiss(ack)){setAck(false);onDismissed();}}}>Acknowledge observation and require fresh history</button>
      </>}
    </>}
    <button type="button" onClick={onLocalAI}>Open Local AI</button>
    <p>App-session guard only, not restart durable. No automatic retry or production ranking authority.</p>
  </section>;
}
