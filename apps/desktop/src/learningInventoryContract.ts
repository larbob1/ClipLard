// Synthetic learning records only. No production ranking authority.
export type LearningInventoryRequest={campaign_id:string;page:number};
export type LearningRevision={revision:number;semantic:number;heuristic:number;action:"apply"|"reset";created_at:number;evidence_sha256:string};
export type LearningInventory={selection:LearningInventoryRequest;observed_at:number;revision:number;semantic:number;heuristic:number;default_semantic:40;page_size:25;page_limit:39;total:number;items:LearningRevision[]};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const weight=(v:unknown):v is number=>int(v,0,100)&&v%5===0;
const emptyEvidence="44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a";
export function validLearningInventoryRequest(v:unknown):v is LearningInventoryRequest{
  return obj(v)&&exact(v,["campaign_id","page"])&&hex(v.campaign_id,32)&&int(v.page,0,39);
}
export function parseLearningInventory(v:unknown,r:LearningInventoryRequest):LearningInventory{
  const positive=["simulated","read_only","recorded_history_checked"];
  const negative=["evidence_payloads_disclosed","proposal_executed","revision_written","automatic_apply","production_enabled","platform_contacted","publishing_enabled"];
  if(!validLearningInventoryRequest(r)||!obj(v)||!exact(v,["schema_version","selection","observed_at","revision","semantic","heuristic","default_semantic","page_size","page_limit","total","items",...positive,...negative])||
    v.schema_version!==1||!validLearningInventoryRequest(v.selection)||v.selection.campaign_id!==r.campaign_id||v.selection.page!==r.page||
    !int(v.observed_at,0,4102444800)||!int(v.revision,0,1000)||v.total!==v.revision||
    !weight(v.semantic)||v.heuristic!==100-v.semantic||v.default_semantic!==40||(!v.revision&&v.semantic!==40)||
    v.page_size!==25||v.page_limit!==39||!Array.isArray(v.items)||v.items.length!==Math.min(25,Math.max(0,v.revision-r.page*25))||
    !positive.every(k=>v[k]===true)||!negative.every(k=>v[k]===false))throw Error("Invalid synthetic learning inventory");
  const items:LearningRevision[]=[];
  for(const x of v.items){
    const previous=items[items.length-1];
    if(!obj(x)||!exact(x,["revision","semantic","heuristic","action","created_at","evidence_sha256"])||
      !int(x.revision,1,1000)||x.revision!==v.revision-r.page*25-items.length||
      !weight(x.semantic)||x.heuristic!==100-x.semantic||(x.action!=="apply"&&x.action!=="reset")||
      !int(x.created_at,0,v.observed_at)||!hex(x.evidence_sha256,64)||
      (x.action==="reset"&&(x.semantic!==40||x.evidence_sha256!==emptyEvidence))||
      (x.action==="apply"&&x.evidence_sha256===emptyEvidence)||
      (x.revision===1&&x.action==="apply"&&Math.abs(x.semantic-40)!==5)||
      (previous&&(previous.created_at<x.created_at||previous.action==="apply"&&Math.abs(previous.semantic-x.semantic)!==5))||
      (x.revision===v.revision&&x.semantic!==v.semantic))throw Error("Invalid recorded learning revision");
    items.push({revision:x.revision,semantic:x.semantic,heuristic:100-x.semantic,action:x.action,created_at:x.created_at,evidence_sha256:x.evidence_sha256});
  }
  return {selection:{...r},observed_at:v.observed_at,revision:v.revision,semantic:v.semantic,heuristic:100-v.semantic,default_semantic:40,page_size:25,page_limit:39,total:v.revision,items};
}
export function visibleLearningInventory(result:LearningInventory|null,request:LearningInventoryRequest,available:boolean):LearningInventory|null{
  return available&&result&&validLearningInventoryRequest(request)&&result.selection.campaign_id===request.campaign_id&&result.selection.page===request.page?result:null;
}
export function learningPageNavigation(result:LearningInventory|null):{previous:boolean;next:boolean}{
  return {previous:!!result&&result.selection.page>0,next:!!result&&result.selection.page<result.page_limit&&(result.selection.page+1)*result.page_size<result.total};
}

export const LEARNING_FIXTURES=["semantic_gain_v1","heuristic_gain_v1","flat_scores_v1","holdout_conflict_v1","insufficient_samples_v1"] as const;
export type LearningFixtureId=typeof LEARNING_FIXTURES[number];
export type LearningProposalRequest={campaign_id:string;expected_revision:number;expected_semantic:number;fixture_id:LearningFixtureId};
export type LearningLoss={baseline_sum:number;candidate_sum:number};
export type LearningEvaluation={schema_version:1;simulated:true;publishing_enabled:false;automatic_apply:false;training_count:number;holdout_count:number;baseline_semantic:number;proposed_semantic:number|null;evaluated_semantic:number|null;training_loss:LearningLoss|null;holdout_loss:LearningLoss|null;minimum_mean_squared_gain:10000;status:"insufficient_samples"|"no_training_gain"|"holdout_rejected"|"review_proposal"};
export type LearningEvidence={fixture_sha256:string;report:LearningEvaluation};
export type LearningProposal={selection:LearningProposalRequest;observed_at:number;revision:number;semantic:number;heuristic:number;evidence:LearningEvidence;evidence_sha256:string;proposal_sha256:string;can_review_apply:boolean};
type FixtureRow={clip_id:string;source_group:string;heuristic:number;semantic:number;views:number;completed_views:number};
export function validLearningFixture(v:unknown):v is LearningFixtureId{
  return typeof v==="string"&&(LEARNING_FIXTURES as readonly string[]).includes(v);
}
export function validLearningProposalRequest(v:unknown):v is LearningProposalRequest{
  return obj(v)&&exact(v,["campaign_id","expected_revision","expected_semantic","fixture_id"])&&hex(v.campaign_id,32)&&int(v.expected_revision,0,1000)&&weight(v.expected_semantic)&&validLearningFixture(v.fixture_id);
}
// All values in the fixed fixture/evidence schemas are ASCII keys, ASCII
// identifiers, booleans, null, or bounded integers. Canonical ordering is
// therefore identical to Python json.dumps(sort_keys=True,separators=(",",":")).
export function canonicalLearningValue(v:unknown):string{
  if(v===null||typeof v==="boolean"||typeof v==="number"&&Number.isSafeInteger(v)||typeof v==="string"&&!/[^\x20-\x7e]/.test(v))return JSON.stringify(v);
  if(Array.isArray(v))return "["+v.map(canonicalLearningValue).join(",")+"]";
  if(obj(v))return "{"+Object.keys(v).sort().map(k=>canonicalLearningValue(k)+":"+canonicalLearningValue(v[k])).join(",")+"}";
  throw Error("Unsupported canonical learning value");
}
export function learningFixturePartitions(id:LearningFixtureId):{training:FixtureRow[];holdout:FixtureRow[]}{
  if(!validLearningFixture(id))throw Error("Invalid synthetic learning fixture");
  const trainingCompleted=id==="heuristic_gain_v1"?10:90,holdoutCompleted=id==="holdout_conflict_v1"?10:trainingCompleted;
  const heuristic=id==="flat_scores_v1"?50:10,semantic=id==="flat_scores_v1"?50:90;
  function batch(prefix:string,count:number,completed:number):FixtureRow[]{
    return Array.from({length:count},(_,i)=>({clip_id:prefix+"c"+String(i).padStart(2,"0"),source_group:prefix+"s"+String(i).padStart(2,"0"),heuristic,semantic,views:100,completed_views:completed}));
  }
  return {training:batch("train",id==="insufficient_samples_v1"?9:10,trainingCompleted),holdout:batch("holdout",10,holdoutCompleted)};
}
function learningLoss(rows:FixtureRow[],semantic:number):number{
  return rows.reduce((sum,row)=>sum+(row.heuristic*(100-semantic)+row.semantic*semantic-Math.floor((10000*row.completed_views+Math.floor(row.views/2))/row.views))**2,0);
}
export function evaluateLearningFixture(id:LearningFixtureId,base:number):LearningEvaluation{
  if(!weight(base))throw Error("Invalid synthetic baseline");
  const {training,holdout}=learningFixturePartitions(id);
  const initial:LearningEvaluation={schema_version:1,simulated:true,publishing_enabled:false,automatic_apply:false,training_count:training.length,holdout_count:holdout.length,baseline_semantic:base,proposed_semantic:null,evaluated_semantic:null,training_loss:null,holdout_loss:null,minimum_mean_squared_gain:10000,status:"insufficient_samples"};
  if(Math.min(training.length,holdout.length)<10)return initial;
  const choices=[base-5,base+5].filter(v=>v>=0&&v<=100).sort((a,b)=>learningLoss(training,a)-learningLoss(training,b)||a-b);
  const candidate=choices[0],training_loss={baseline_sum:learningLoss(training,base),candidate_sum:learningLoss(training,candidate)};
  const evaluated={...initial,evaluated_semantic:candidate,training_loss};
  if(training_loss.baseline_sum-training_loss.candidate_sum<10000*training.length)return {...evaluated,status:"no_training_gain"};
  const holdout_loss={baseline_sum:learningLoss(holdout,base),candidate_sum:learningLoss(holdout,candidate)};
  if(holdout_loss.baseline_sum-holdout_loss.candidate_sum<10000*holdout.length)return {...evaluated,holdout_loss,status:"holdout_rejected"};
  return {...evaluated,holdout_loss,proposed_semantic:candidate,status:"review_proposal"};
}
export async function expectedLearningEvidence(r:LearningProposalRequest,hash:(s:string)=>Promise<string>):Promise<LearningEvidence>{
  if(!validLearningProposalRequest(r))throw Error("Invalid synthetic learning proposal request");
  return {fixture_sha256:await hash(canonicalLearningValue(learningFixturePartitions(r.fixture_id))),report:evaluateLearningFixture(r.fixture_id,r.expected_semantic)};
}
export function canonicalLearningProposal(r:LearningProposalRequest,evidence:LearningEvidence):string{
  return canonicalLearningValue({campaign_id:r.campaign_id,revision:r.expected_revision,evidence});
}
export async function verifyLearningProposal(v:unknown,r:LearningProposalRequest,hash:(s:string)=>Promise<string>):Promise<LearningProposal>{
  const positive=["simulated","read_only","recorded_history_checked","fixture_generated"];
  const negative=["fixture_rows_disclosed","revision_written","automatic_apply","production_enabled","model_training_performed","live_metrics_used","platform_contacted","publishing_enabled"];
  if(!validLearningProposalRequest(r)||!obj(v)||!exact(v,["schema_version","selection","observed_at","revision","semantic","heuristic","default_semantic","evidence","evidence_sha256","proposal_sha256","can_review_apply",...positive,...negative])||
    v.schema_version!==1||!validLearningProposalRequest(v.selection)||canonicalLearningValue(v.selection)!==canonicalLearningValue(r)||
    !int(v.observed_at,0,4102444800)||v.revision!==r.expected_revision||v.semantic!==r.expected_semantic||v.heuristic!==100-r.expected_semantic||v.default_semantic!==40||
    !hex(v.evidence_sha256,64)||!hex(v.proposal_sha256,64)||!positive.every(k=>v[k]===true)||!negative.every(k=>v[k]===false))
    throw Error("Invalid synthetic learning proposal");
  const evidence=await expectedLearningEvidence(r,hash);
  if(canonicalLearningValue(v.evidence)!==canonicalLearningValue(evidence)||
    await hash(canonicalLearningValue(evidence))!==v.evidence_sha256||
    await hash(canonicalLearningProposal(r,evidence))!==v.proposal_sha256||
    v.can_review_apply!==(r.expected_revision<1000&&evidence.report.status==="review_proposal"))
    throw Error("Synthetic learning proposal evidence mismatch");
  return {selection:{...r},observed_at:v.observed_at,revision:r.expected_revision,semantic:r.expected_semantic,heuristic:100-r.expected_semantic,evidence,evidence_sha256:v.evidence_sha256,proposal_sha256:v.proposal_sha256,can_review_apply:r.expected_revision<1000&&evidence.report.status==="review_proposal"};
}
export function learningProposalSelection(inventory:LearningInventory|null,fixture:LearningFixtureId):LearningProposalRequest|null{
  if(!inventory)return null;
  const r={campaign_id:inventory.selection.campaign_id,expected_revision:inventory.revision,expected_semantic:inventory.semantic,fixture_id:fixture};
  return validLearningProposalRequest(r)?r:null;
}
export function matchesLearningProposal(proposal:LearningProposal,inventory:LearningInventory,fixture:LearningFixtureId):boolean{
  const r=learningProposalSelection(inventory,fixture);
  return !!r&&canonicalLearningValue(r)===canonicalLearningValue(proposal.selection)&&proposal.observed_at>=inventory.observed_at&&proposal.revision===inventory.revision&&proposal.semantic===inventory.semantic&&proposal.heuristic===inventory.heuristic;
}

export function visibleLearningProposal(proposal:LearningProposal|null,inventory:LearningInventory|null,fixture:LearningFixtureId,available:boolean):LearningProposal|null{
  return available&&proposal&&inventory&&matchesLearningProposal(proposal,inventory,fixture)?proposal:null;
}
export function learningProposalReviewStatus(proposal:LearningProposal):string{
  switch(proposal.evidence.report.status){
    case "insufficient_samples":return "Rejected: fewer than ten independent source groups in a partition.";
    case "no_training_gain":return "Rejected: training improvement is below the required mean squared gain.";
    case "holdout_rejected":return "Rejected: the training-selected candidate did not meet the independent holdout gain requirement.";
    case "review_proposal":return proposal.can_review_apply?"Eligible for separate review; no change applied.":"Evaluation passed, but the revision capacity is exhausted; no change can be applied.";
  }
}
