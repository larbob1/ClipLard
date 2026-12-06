import {useRef,useState} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readLearningInventory,prepareLearningProposal} from "./backend";
import {validLearningInventoryRequest,visibleLearningInventory,learningPageNavigation,LEARNING_FIXTURES,validLearningFixture,learningProposalSelection,matchesLearningProposal,visibleLearningProposal,learningProposalReviewStatus,type LearningFixtureId,type LearningProposal,type LearningInventory} from "./learningInventoryContract";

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
    <p>Fixture generation, losses and all three digests were independently checked in the frontend. No preference revision has been written. Applying or resetting preferences is not available in this review.</p>
  </div>;
}
export function LearningInventoryPanel({source}:{source:CampaignReviewSource}){
  const [campaign,setCampaign]=useState(""),[page,setPage]=useState(0),[inventory,setInventory]=useState<LearningInventory|null>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  const [fixture,setFixture]=useState<LearningFixtureId>("semantic_gain_v1"),[proposal,setProposal]=useState<LearningProposal|null>(null),[proposalError,setProposalError]=useState("");
  function clearProposal(){setProposal(null);setProposalError("");}
  const available=campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign;
  const blocked=busy||source.loading;
  const request={campaign_id:campaign,page};
  const selected=visibleLearningInventory(inventory,request,available&&!busy);
  const nav=learningPageNavigation(selected);
  const proposalRequest=learningProposalSelection(selected,fixture);
  const reviewed=visibleLearningProposal(proposal,selected,fixture,!blocked);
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
      {reviewed?<ProposalReview proposal={reviewed}/>:<p>No verified proposal selected.</p>}
    </section>}
    <p>No preference revision changes, production ranking changes or publishing occurs in this browser.</p>
  </section>;
}
