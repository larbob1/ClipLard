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
