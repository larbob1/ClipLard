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

export type LearningChangeBase={campaign_id:string;expected_revision:number;expected_semantic:number};
export type LearningResetPreparation=LearningChangeBase&{mode:"prepare_reset"};
export type LearningApplyRequest=LearningChangeBase&{mode:"apply";confirmed:true;fixture_id:LearningFixtureId;proposal_sha256:string;evidence_sha256:string};
export type LearningResetRequest=LearningChangeBase&{mode:"reset";confirmed:true;plan_sha256:string};
export type LearningChangeRequest=LearningResetPreparation|LearningApplyRequest|LearningResetRequest;
export type LearningWriteRequest=LearningApplyRequest|LearningResetRequest;
type LearningPlanBase=LearningChangeBase&{next_revision:number;next_semantic:number;evidence_sha256:string};
export type LearningChangePlan=(LearningPlanBase&({action:"apply";fixture_id:LearningFixtureId;proposal_sha256:string}|{action:"reset"}))&{plan_sha256:string};
export type LearningChangeResult={selection:LearningChangeRequest;observed_at:number;previous_head:LearningRevision|null;head:LearningRevision|null;plan:LearningChangePlan;revision_written:boolean};
export function validLearningChangeRequest(v:unknown):v is LearningChangeRequest{
  if(!obj(v)||!hex(v.campaign_id,32)||!int(v.expected_revision,0,999)||!weight(v.expected_semantic))return false;
  const keys=["mode","campaign_id","expected_revision","expected_semantic"];
  if(v.mode==="prepare_reset")return exact(v,keys);
  if(v.confirmed!==true)return false;
  if(v.mode==="apply")return exact(v,[...keys,"confirmed","fixture_id","proposal_sha256","evidence_sha256"])&&validLearningFixture(v.fixture_id)&&hex(v.proposal_sha256,64)&&hex(v.evidence_sha256,64);
  return v.mode==="reset"&&exact(v,[...keys,"confirmed","plan_sha256"])&&hex(v.plan_sha256,64);
}
export async function expectedLearningChangePlan(r:LearningChangeRequest,hash:(s:string)=>Promise<string>):Promise<LearningChangePlan>{
  if(!validLearningChangeRequest(r))throw Error("Invalid learning change request");
  const base={campaign_id:r.campaign_id,expected_revision:r.expected_revision,expected_semantic:r.expected_semantic,next_revision:r.expected_revision+1};
  if(r.mode==="apply"){
    const selection={campaign_id:r.campaign_id,expected_revision:r.expected_revision,expected_semantic:r.expected_semantic,fixture_id:r.fixture_id};
    const evidence=await expectedLearningEvidence(selection,hash);
    if(evidence.report.status!=="review_proposal"||evidence.report.proposed_semantic===null||
      await hash(canonicalLearningValue(evidence))!==r.evidence_sha256||await hash(canonicalLearningProposal(selection,evidence))!==r.proposal_sha256)
      throw Error("Exact eligible synthetic proposal required");
    const plan={...base,action:"apply" as const,next_semantic:evidence.report.proposed_semantic,evidence_sha256:r.evidence_sha256,fixture_id:r.fixture_id,proposal_sha256:r.proposal_sha256};
    return {...plan,plan_sha256:await hash(canonicalLearningValue(plan))};
  }
  const plan={...base,action:"reset" as const,next_semantic:40,evidence_sha256:emptyEvidence};
  const plan_sha256=await hash(canonicalLearningValue(plan));
  if(r.mode==="reset"&&r.plan_sha256!==plan_sha256)throw Error("Exact reviewed reset plan required");
  return {...plan,plan_sha256};
}
function parseLearningHead(v:unknown,revision:number,semantic:number,now:number):LearningRevision|null{
  if(revision===0){if(v!==null||semantic!==40)throw Error("Invalid empty learning head");return null;}
  if(!obj(v)||!exact(v,["revision","semantic","heuristic","action","created_at","evidence_sha256"])||
    v.revision!==revision||v.semantic!==semantic||!weight(semantic)||v.heuristic!==100-semantic||
    (v.action!=="apply"&&v.action!=="reset")||!int(v.created_at,0,now)||!hex(v.evidence_sha256,64)||
    (v.action==="reset"&&(semantic!==40||v.evidence_sha256!==emptyEvidence))||
    (v.action==="apply"&&(v.evidence_sha256===emptyEvidence||revision===1&&Math.abs(semantic-40)!==5)))throw Error("Invalid recorded learning head");
  return {revision,semantic,heuristic:100-semantic,action:v.action,created_at:v.created_at,evidence_sha256:v.evidence_sha256};
}
export async function verifyLearningChange(v:unknown,r:LearningChangeRequest,hash:(s:string)=>Promise<string>):Promise<LearningChangeResult>{
  const plan=await expectedLearningChangePlan(r,hash),write=r.mode!=="prepare_reset";
  const negative=["automatic_apply","production_enabled","model_training_performed","live_metrics_used","platform_contacted","publishing_enabled"];
  if(!obj(v)||!exact(v,["schema_version","selection","observed_at","previous_head","head","plan","simulated","read_only","recorded_history_checked","revision_written",...negative])||
    v.schema_version!==1||!validLearningChangeRequest(v.selection)||canonicalLearningValue(v.selection)!==canonicalLearningValue(r)||
    !int(v.observed_at,0,4102444800)||v.simulated!==true||v.recorded_history_checked!==true||v.read_only!==!write||
    v.revision_written!==write||!negative.every(k=>v[k]===false)||canonicalLearningValue(v.plan)!==canonicalLearningValue(plan))
    throw Error("Invalid learning change result");
  const previous_head=parseLearningHead(v.previous_head,r.expected_revision,r.expected_semantic,v.observed_at);
  const head=parseLearningHead(v.head,write?plan.next_revision:r.expected_revision,write?plan.next_semantic:r.expected_semantic,v.observed_at);
  if(write){
    if(!head||head.action!==plan.action||head.created_at!==v.observed_at||head.evidence_sha256!==plan.evidence_sha256)throw Error("Learning append receipt mismatch");
  }else if(canonicalLearningValue(head)!==canonicalLearningValue(previous_head))throw Error("Read-only reset observation changed head");
  return {selection:{...r},observed_at:v.observed_at,previous_head,head,plan,revision_written:write};
}
export function learningResetSelection(inventory:LearningInventory|null):LearningResetPreparation|null{
  if(!inventory)return null;
  const r={mode:"prepare_reset" as const,campaign_id:inventory.selection.campaign_id,expected_revision:inventory.revision,expected_semantic:inventory.semantic};
  return validLearningChangeRequest(r)?r:null;
}
export function matchesLearningChangeBaseline(result:LearningChangeResult,inventory:LearningInventory):boolean{
  const r=result.selection;
  if(r.campaign_id!==inventory.selection.campaign_id||r.expected_revision!==inventory.revision||r.expected_semantic!==inventory.semantic||result.observed_at<inventory.observed_at)return false;
  if(inventory.revision===0)return result.previous_head===null;
  if(!result.previous_head||result.previous_head.revision!==inventory.revision||result.previous_head.semantic!==inventory.semantic||result.previous_head.created_at>inventory.observed_at)return false;
  const known=inventory.items.find(item=>item.revision===inventory.revision);
  return !known||canonicalLearningValue(known)===canonicalLearningValue(result.previous_head);
}
export function learningConfirmedApply(proposal:LearningProposal|null,inventory:LearningInventory|null,fixture:LearningFixtureId,confirmed:boolean):LearningApplyRequest|null{
  if(confirmed!==true||!proposal||!inventory||!matchesLearningProposal(proposal,inventory,fixture)||!proposal.can_review_apply||proposal.evidence.report.status!=="review_proposal")return null;
  const r={...proposal.selection,mode:"apply" as const,confirmed:true as const,proposal_sha256:proposal.proposal_sha256,evidence_sha256:proposal.evidence_sha256};
  return validLearningChangeRequest(r)?r:null;
}
export function learningConfirmedReset(prepared:LearningChangeResult|null,inventory:LearningInventory|null,confirmed:boolean):LearningResetRequest|null{
  if(confirmed!==true||!prepared||!inventory||prepared.selection.mode!=="prepare_reset"||prepared.revision_written||prepared.plan.action!=="reset"||!matchesLearningChangeBaseline(prepared,inventory))return null;
  const r={mode:"reset" as const,campaign_id:prepared.selection.campaign_id,expected_revision:prepared.selection.expected_revision,expected_semantic:prepared.selection.expected_semantic,confirmed:true as const,plan_sha256:prepared.plan.plan_sha256};
  return validLearningChangeRequest(r)?r:null;
}

export type LearningReviewedChange={mode:"apply";proposal:LearningProposal}|{mode:"reset";prepared:LearningChangeResult};
export type LearningWriteReference={campaign_id:string;revision:number;semantic:number;action:"apply"|"reset";evidence_sha256:string;review_sha256:string;reviewed_at:number;previous_head:LearningRevision|null};
export type LearningWriteSession={state:"idle"}|{state:"pending"|"uncertain";reference:LearningWriteReference}|{state:"verified";reference:LearningWriteReference;receipt:LearningChangeResult};
export function beginLearningWrite(owner:LearningWriteSession,r:LearningWriteRequest,review:LearningReviewedChange,inventory:LearningInventory):LearningWriteSession|null{
  if(owner.state!=="idle"||!validLearningChangeRequest(r)||inventory.selection.page!==0||r.mode!==review.mode)return null;
  const previous=inventory.revision===0?null:inventory.items[0];
  if(inventory.revision>0&&(!previous||previous.revision!==inventory.revision||previous.semantic!==inventory.semantic))return null;
  let expected:LearningWriteRequest|null,semantic:number|null,evidence:string,reviewDigest:string,reviewedAt:number;
  if(review.mode==="apply"){
    const p=review.proposal;
    expected=learningConfirmedApply(p,inventory,p.selection.fixture_id,true);
    semantic=p.evidence.report.proposed_semantic;evidence=p.evidence_sha256;reviewDigest=p.proposal_sha256;reviewedAt=p.observed_at;
  }else{
    const p=review.prepared;
    expected=learningConfirmedReset(p,inventory,true);
    semantic=p.plan.next_semantic;evidence=p.plan.evidence_sha256;reviewDigest=p.plan.plan_sha256;reviewedAt=p.observed_at;
    if(semantic!==40||evidence!==emptyEvidence)return null;
  }
  if(!expected||canonicalLearningValue(expected)!==canonicalLearningValue(r)||!weight(semantic)||!hex(evidence,64)||!hex(reviewDigest,64)||!int(reviewedAt,inventory.observed_at,4102444800))return null;
  return {state:"pending",reference:{campaign_id:r.campaign_id,revision:r.expected_revision+1,semantic,action:r.mode,evidence_sha256:evidence,review_sha256:reviewDigest,reviewed_at:reviewedAt,previous_head:previous?{...previous}:null}};
}
export function settleLearningWrite(owner:LearningWriteSession,pending:LearningWriteSession,receipt:LearningChangeResult|null,r:LearningWriteRequest,inventory:LearningInventory):LearningWriteSession{
  if(owner!==pending||pending.state!=="pending")return owner;
  const x=pending.reference,h=receipt?.head;
  const matches=receipt&&h&&receipt.revision_written&&canonicalLearningValue(receipt.selection)===canonicalLearningValue(r)&&matchesLearningChangeBaseline(receipt,inventory)&&
    canonicalLearningValue(receipt.previous_head)===canonicalLearningValue(x.previous_head)&&receipt.observed_at>=x.reviewed_at&&h.created_at===receipt.observed_at&&
    h.revision===x.revision&&h.semantic===x.semantic&&h.heuristic===100-x.semantic&&h.action===x.action&&h.evidence_sha256===x.evidence_sha256&&
    receipt.plan.next_revision===x.revision&&receipt.plan.next_semantic===x.semantic&&receipt.plan.action===x.action&&receipt.plan.evidence_sha256===x.evidence_sha256&&
    (receipt.plan.action==="apply"?receipt.plan.proposal_sha256:receipt.plan.plan_sha256)===x.review_sha256;
  return matches&&receipt?{state:"verified",reference:x,receipt}:{state:"uncertain",reference:x};
}
export function dismissLearningWrite(owner:LearningWriteSession,ack:boolean):LearningWriteSession{
  return owner.state==="verified"&&ack===true?{state:"idle"}:owner;
}

export type LearningRecoveryObservation={reference:LearningWriteReference;observed_at:number;target:LearningRevision|null;previous:LearningRevision|null;head:LearningRevision|null;previous_matches:boolean;status:"matching"|"conflicting"|"absent"};
export type LearningRecoverySession={state:"idle"}|{state:"checking"|"unavailable";owner:LearningWriteSession}|{state:"observed";owner:LearningWriteSession;observation:LearningRecoveryObservation};
function recoveryHead(v:unknown,now:number):LearningRevision|null{
  if(v===null)return null;
  if(!obj(v)||!int(v.revision,1,1000)||!weight(v.semantic))throw Error("Invalid historical learning revision");
  return parseLearningHead(v,v.revision,v.semantic,now);
}
export function validLearningRecoveryReference(v:unknown):v is LearningWriteReference{
  if(!obj(v)||!exact(v,["campaign_id","revision","semantic","action","evidence_sha256","review_sha256","reviewed_at","previous_head"])||
    !hex(v.campaign_id,32)||!int(v.revision,1,1000)||!weight(v.semantic)||!int(v.reviewed_at,0,4102444800)||
    !hex(v.evidence_sha256,64)||!hex(v.review_sha256,64)||(v.action!=="apply"&&v.action!=="reset"))return false;
  try{
    const previous=recoveryHead(v.previous_head,v.reviewed_at);
    if(v.revision===1?previous!==null:previous?.revision!==v.revision-1)return false;
    return v.action==="reset"?v.semantic===40&&v.evidence_sha256===emptyEvidence:Math.abs(v.semantic-(previous?.semantic??40))===5&&v.evidence_sha256!==emptyEvidence;
  }catch{return false;}
}
export function parseLearningRecovery(v:unknown,r:LearningWriteReference):LearningRecoveryObservation{
  const negative=["evidence_payloads_disclosed","review_digest_persisted","write_attempt_verified","absence_proves_failure","revision_written","automatic_apply","production_enabled","model_training_performed","live_metrics_used","platform_contacted","publishing_enabled"];
  if(!validLearningRecoveryReference(r)||!obj(v)||!exact(v,["schema_version","reference","observed_at","target","previous","head","previous_matches","status","simulated","read_only","recorded_history_checked",...negative])||
    v.schema_version!==1||!validLearningRecoveryReference(v.reference)||canonicalLearningValue(v.reference)!==canonicalLearningValue(r)||
    !int(v.observed_at,r.reviewed_at,4102444800)||v.simulated!==true||v.read_only!==true||v.recorded_history_checked!==true||!negative.every(k=>v[k]===false))throw Error("Invalid learning recovery observation");
  const target=recoveryHead(v.target,v.observed_at),previous=recoveryHead(v.previous,v.observed_at),head=recoveryHead(v.head,v.observed_at);
  const latest=head?.revision??0;
  if((latest>=r.revision?target?.revision!==r.revision:target!==null)||
    (r.revision>1&&latest>=r.revision-1?previous?.revision!==r.revision-1:previous!==null)||
    (target&&head&&(target.created_at>head.created_at||target.revision===latest&&canonicalLearningValue(target)!==canonicalLearningValue(head)))||
    (previous&&head&&(previous.created_at>head.created_at||previous.revision===latest&&canonicalLearningValue(previous)!==canonicalLearningValue(head)))||
    (target&&previous&&(target.created_at<previous.created_at||target.action==="apply"&&Math.abs(target.semantic-previous.semantic)!==5)))throw Error("Inconsistent historical learning revisions");
  if(head&&target&&head.revision===target.revision+1&&head.action==="apply"&&Math.abs(head.semantic-target.semantic)!==5)throw Error("Inconsistent adjacent learning revision");
  const previous_matches=canonicalLearningValue(previous)===canonicalLearningValue(r.previous_head);
  const status=target===null?"absent":previous_matches&&target.semantic===r.semantic&&target.action===r.action&&target.evidence_sha256===r.evidence_sha256&&target.created_at>=r.reviewed_at?"matching":"conflicting";
  if(v.previous_matches!==previous_matches||v.status!==status)throw Error("Invalid learning recovery classification");
  return {reference:structuredClone(r),observed_at:v.observed_at,target,previous,head,previous_matches,status};
}
export function beginLearningRecovery(owner:LearningWriteSession,current:LearningRecoverySession):LearningRecoverySession|null{
  return owner.state==="uncertain"&&current.state!=="checking"&&validLearningRecoveryReference(owner.reference)?{state:"checking",owner}:null;
}
export function settleLearningRecovery(owner:LearningWriteSession,current:LearningRecoverySession,checking:LearningRecoverySession,observation:LearningRecoveryObservation|null):LearningRecoverySession{
  if(current!==checking||checking.state!=="checking"||checking.owner!==owner||owner.state!=="uncertain")return current;
  return observation&&canonicalLearningValue(observation.reference)===canonicalLearningValue(owner.reference)&&int(observation.observed_at,owner.reference.reviewed_at,4102444800)?{state:"observed",owner,observation}:{state:"unavailable",owner};
}
export function acknowledgeLearningRecovery(owner:LearningWriteSession,recovery:LearningRecoverySession,ack:boolean):LearningWriteSession{
  if(owner.state==="verified")return dismissLearningWrite(owner,ack);
  return owner.state==="uncertain"&&recovery.state==="observed"&&recovery.owner===owner&&ack===true&&validLearningRecoveryReference(recovery.observation.reference)&&canonicalLearningValue(recovery.observation.reference)===canonicalLearningValue(owner.reference)&&int(recovery.observation.observed_at,owner.reference.reviewed_at,4102444800)?{state:"idle"}:owner;
}
