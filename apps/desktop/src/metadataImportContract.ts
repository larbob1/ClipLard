// Local metadata only. The Python file policy and transaction remain authoritative.
export type ImportProvider="youtube"|"twitch"|"rss";
export type ImportSelection={campaign_id:string;provider:ImportProvider;path:string;feed_id:string|null;include:string[];exclude:string[];limit:number};
export type ImportRequest=ImportSelection&({mode:"preview"}|{mode:"apply";confirmed:true;plan_sha256:string});
export type ImportItem={provider:ImportProvider;source_id:string;creator_id:string;title:string;duration_seconds:number|null;entry_sha256:string;prior_sha256:string|null;prior_first_seen:number|null;prior_last_seen:number|null;already_linked:boolean;rights_status:"unverified"};
export type ImportPlan={schema_version:1;campaign_id:string;campaign_mode:"manual"|"semi_automatic"|"autonomous";provider:ImportProvider;feed_id:string|null;include:string[];exclude:string[];limit:number;path_sha256:string;file_sha256:string;file_bytes:number;existing_metadata_shared_across_campaigns:true;parsed_count:number;examined_count:number;duplicate_count:number;filtered_count:number;selected_count:number;new_metadata_count:number;existing_metadata_count:number;new_link_count:number;items:ImportItem[];plan_sha256:string};
export type ImportAppliedItem={provider:ImportProvider;source_id:string;entry_sha256:string;stored_sha256:string;first_seen:number;last_seen:number;created:boolean;link_created:boolean;rights_status:"unverified"};
export type ImportReceipt={applied_count:number;created_count:number;updated_count:number;link_created_count:number;items:ImportAppliedItem[]};
export type ImportResult={mode:ImportRequest["mode"];campaign_id:string;observed_at:number;plan:ImportPlan;receipt:ImportReceipt|null};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
const text=(v:unknown,n:number):v is string=>typeof v==="string"&&!!v.trim()&&Array.from(v).length<=n&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v);
const terms=(v:unknown):v is string[]=>Array.isArray(v)&&v.length<=20&&Array.from(v).every(t=>text(t,100));
const equalTerms=(v:unknown,t:string[])=>terms(v)&&v.length===t.length&&v.every((x,i)=>x===t[i]);
const fields=["mode","campaign_id","provider","path","feed_id","include","exclude","limit"];
const epoch=4102444800;
export function validImportRequest(v:unknown):v is ImportRequest{
  if(!obj(v)||(v.mode!=="preview"&&v.mode!=="apply")||!exact(v,v.mode==="apply"?[...fields,"confirmed","plan_sha256"]:fields)||
    !hex(v.campaign_id,32)||(v.provider!=="youtube"&&v.provider!=="twitch"&&v.provider!=="rss")||
    !text(v.path,4096)||!int(v.limit,1,100)||!terms(v.include)||!terms(v.exclude)||
    (v.provider==="rss"?!text(v.feed_id,200):v.feed_id!==null))return false;
  const path=v.path,win=/^[A-Za-z]:[\\/]/.test(path);
  if(!(win||path.startsWith("/")&&!path.startsWith("//")&&!path.includes("\\"))||
    path.split(/[\\/]/).includes("..")||!(v.provider==="rss"?/\.(xml|rss)$/i.test(path):/\.json$/i.test(path)))return false;
  return (v.mode==="preview"||v.confirmed===true&&hex(v.plan_sha256,64))&&new TextEncoder().encode(JSON.stringify(v)).length<=16384;
}
export function canonicalImportPlan(plan:ImportPlan):string{
  const {plan_sha256:_,...rest}=plan;
  function sorted(v:unknown):unknown{
    if(Array.isArray(v))return v.map(sorted);
    if(obj(v))return Object.fromEntries(Object.keys(v).sort().map(k=>[k,sorted(v[k])]));
    return v;
  }
  return JSON.stringify(sorted(rest)).replace(/[\u007f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
}
export function parseImportResult(v:unknown,r:ImportRequest):ImportResult{
  const write=r.mode==="apply",negative=["source_registered","media_acquired","network_contacted","permission_granted","publishing_enabled"];
  if(!validImportRequest(r)||!obj(v)||!exact(v,["schema_version","mode","campaign_id","observed_at","plan","receipt","read_only","metadata_written",...negative])||
    v.schema_version!==1||v.mode!==r.mode||v.campaign_id!==r.campaign_id||!int(v.observed_at,0,epoch)||v.read_only!==!write||v.metadata_written!==write||
    !negative.every(k=>v[k]===false))throw Error("Invalid metadata import response");
  const p=v.plan;
  if(!obj(p)||!exact(p,["schema_version","campaign_id","campaign_mode","provider","feed_id","include","exclude","limit","path_sha256","file_sha256","file_bytes","existing_metadata_shared_across_campaigns","parsed_count","examined_count","duplicate_count","filtered_count","selected_count","new_metadata_count","existing_metadata_count","new_link_count","items","plan_sha256"])||
    p.schema_version!==1||p.campaign_id!==r.campaign_id||p.provider!==r.provider||p.feed_id!==r.feed_id||p.limit!==r.limit||
    (p.campaign_mode!=="manual"&&p.campaign_mode!=="semi_automatic"&&p.campaign_mode!=="autonomous")||
    !equalTerms(p.include,r.include)||!equalTerms(p.exclude,r.exclude)||!hex(p.path_sha256,64)||!hex(p.file_sha256,64)||!hex(p.plan_sha256,64)||
    !int(p.file_bytes,1,2097152)||p.existing_metadata_shared_across_campaigns!==true||!int(p.parsed_count,0,1000)||
    p.examined_count!==Math.min(p.parsed_count,r.limit)||!int(p.examined_count,0,100)||!int(p.duplicate_count,0,p.examined_count)||
    !int(p.filtered_count,0,p.examined_count)||!int(p.selected_count,0,p.examined_count)||
    p.selected_count+p.filtered_count+p.duplicate_count!==p.examined_count||
    !int(p.new_metadata_count,0,p.selected_count)||!int(p.existing_metadata_count,0,p.selected_count)||
    p.new_metadata_count+p.existing_metadata_count!==p.selected_count||!int(p.new_link_count,0,p.selected_count)||
    !Array.isArray(p.items)||p.items.length!==p.selected_count||
    (r.mode==="apply"&&(p.plan_sha256!==r.plan_sha256||p.selected_count===0)))throw Error("Invalid import plan");
  const items:ImportItem[]=[],seen=new Set<string>();
  for(const row of p.items){
    if(!obj(row)||!exact(row,["provider","source_id","creator_id","title","duration_seconds","entry_sha256","prior_sha256","prior_first_seen","prior_last_seen","already_linked","rights_status"])||
      row.provider!==r.provider||!text(row.source_id,256)||seen.has(row.source_id)||!text(row.creator_id,256)||!text(row.title,500)||
      !(row.duration_seconds===null||int(row.duration_seconds,0,90000000000))||!hex(row.entry_sha256,64)||typeof row.already_linked!=="boolean"||
      (row.prior_sha256===null?(row.prior_first_seen!==null||row.prior_last_seen!==null||row.already_linked):
        (!hex(row.prior_sha256,64)||!int(row.prior_first_seen,0,epoch)||!int(row.prior_last_seen,row.prior_first_seen,epoch)))||
      row.rights_status!=="unverified")throw Error("Invalid import plan row");
    if(r.provider==="rss"&&(!hex(row.source_id,64)||row.creator_id!==r.feed_id))throw Error("Invalid RSS identity");
    seen.add(row.source_id);
    items.push({provider:r.provider,source_id:row.source_id,creator_id:row.creator_id,title:row.title,duration_seconds:row.duration_seconds,
      entry_sha256:row.entry_sha256,prior_sha256:row.prior_sha256 as string|null,prior_first_seen:row.prior_first_seen as number|null,
      prior_last_seen:row.prior_last_seen as number|null,already_linked:row.already_linked,rights_status:"unverified"});
  }
  if(items.filter(x=>x.prior_sha256===null).length!==p.new_metadata_count||items.filter(x=>!x.already_linked).length!==p.new_link_count)throw Error("Inconsistent import counts");
  const plan:ImportPlan={schema_version:1,campaign_id:r.campaign_id,campaign_mode:p.campaign_mode,provider:r.provider,feed_id:r.feed_id,include:[...r.include],exclude:[...r.exclude],limit:r.limit,
    path_sha256:p.path_sha256,file_sha256:p.file_sha256,file_bytes:p.file_bytes,existing_metadata_shared_across_campaigns:true,
    parsed_count:p.parsed_count,examined_count:p.examined_count,duplicate_count:p.duplicate_count,filtered_count:p.filtered_count,selected_count:p.selected_count,
    new_metadata_count:p.new_metadata_count,existing_metadata_count:p.existing_metadata_count,new_link_count:p.new_link_count,items,plan_sha256:p.plan_sha256};
  let receipt:ImportReceipt|null=null;
  if(write){
    const x=v.receipt;
    if(!obj(x)||!exact(x,["applied_count","created_count","updated_count","link_created_count","items"])||
      x.applied_count!==plan.selected_count||x.created_count!==plan.new_metadata_count||x.updated_count!==plan.existing_metadata_count||
      x.link_created_count!==plan.new_link_count||!Array.isArray(x.items)||x.items.length!==items.length)throw Error("Invalid import receipt");
    const applied:ImportAppliedItem[]=[];
    for(let i=0;i<items.length;i++){
      const row=x.items[i],expected=items[i],now=v.observed_at;
      if(!obj(row)||!exact(row,["provider","source_id","entry_sha256","stored_sha256","first_seen","last_seen","created","link_created","rights_status"])||
        row.provider!==expected.provider||row.source_id!==expected.source_id||row.entry_sha256!==expected.entry_sha256||
        !hex(row.stored_sha256,64)||row.first_seen!==(expected.prior_first_seen??now)||row.last_seen!==now||
        (expected.prior_last_seen!==null&&now<=expected.prior_last_seen)||row.created!==(expected.prior_sha256===null)||
        row.link_created!==!expected.already_linked||row.rights_status!=="unverified")throw Error("Import receipt row mismatch");
      applied.push({provider:expected.provider,source_id:expected.source_id,entry_sha256:expected.entry_sha256,stored_sha256:row.stored_sha256,
        first_seen:expected.prior_first_seen??now,last_seen:now,created:expected.prior_sha256===null,link_created:!expected.already_linked,rights_status:"unverified"});
    }
    receipt={applied_count:plan.selected_count,created_count:plan.new_metadata_count,updated_count:plan.existing_metadata_count,link_created_count:plan.new_link_count,items:applied};
  }else if(v.receipt!==null)throw Error("Unexpected import receipt");
  return {mode:r.mode,campaign_id:r.campaign_id,observed_at:v.observed_at,plan,receipt};
}

export type ImportPreviewRequest=Extract<ImportRequest,{mode:"preview"}>;
export type ImportApplyRequest=Extract<ImportRequest,{mode:"apply"}>;
export type ImportPreviewSnapshot={request:ImportPreviewRequest;result:ImportResult};
export type ImportWriteReference={campaign_id:string;provider:ImportProvider;plan_sha256:string;file_sha256:string;selected_count:number;items:{source_id:string;entry_sha256:string;prior_sha256:string|null;prior_last_seen:number|null;already_linked:boolean}[]};
export type ImportWriteSession={state:"idle"}|{state:"pending"|"uncertain";reference:ImportWriteReference}|{state:"verified";reference:ImportWriteReference;observed_at:number;receipt:ImportReceipt};
export function matchesImportPreview(snapshot:ImportPreviewSnapshot|null,r:ImportPreviewRequest,available:boolean):boolean{
  if(!available||!snapshot||!validImportRequest(r)||r.mode!=="preview")return false;
  const s=snapshot.request,p=snapshot.result.plan;
  return validImportRequest(s)&&s.mode==="preview"&&snapshot.result.mode==="preview"&&snapshot.result.receipt===null&&
    s.campaign_id===r.campaign_id&&s.provider===r.provider&&s.path===r.path&&s.feed_id===r.feed_id&&s.limit===r.limit&&
    equalTerms(s.include,r.include)&&equalTerms(s.exclude,r.exclude)&&snapshot.result.campaign_id===r.campaign_id&&
    p.campaign_id===r.campaign_id&&p.provider===r.provider&&p.feed_id===r.feed_id&&p.limit===r.limit&&equalTerms(p.include,r.include)&&equalTerms(p.exclude,r.exclude);
}
export function confirmedImportRequest(snapshot:ImportPreviewSnapshot|null,r:ImportPreviewRequest,available:boolean,confirmed:boolean):ImportApplyRequest|null{
  if(confirmed!==true||!snapshot||!matchesImportPreview(snapshot,r,available)||snapshot.result.plan.selected_count===0)return null;
  const request={...r,include:[...r.include],exclude:[...r.exclude],mode:"apply" as const,confirmed:true as const,plan_sha256:snapshot.result.plan.plan_sha256};
  return validImportRequest(request)?request:null;
}
export function beginImportWrite(state:ImportWriteSession,r:ImportApplyRequest,snapshot:ImportPreviewSnapshot):ImportWriteSession|null{
  if(state.state!=="idle"||!validImportRequest(r)||r.mode!=="apply")return null;
  const {confirmed,plan_sha256,...selection}=r;
  const expected=confirmedImportRequest(snapshot,{...selection,mode:"preview"},true,confirmed);
  if(!expected||expected.plan_sha256!==plan_sha256)return null;
  const p=snapshot.result.plan;
  return {state:"pending",reference:{campaign_id:p.campaign_id,provider:p.provider,plan_sha256:p.plan_sha256,file_sha256:p.file_sha256,selected_count:p.selected_count,
    items:p.items.map(({source_id,entry_sha256,prior_sha256,prior_last_seen,already_linked})=>({source_id,entry_sha256,prior_sha256,prior_last_seen,already_linked}))}};
}
export function settleImportWrite(current:ImportWriteSession,pending:ImportWriteSession,result:ImportResult|null,snapshot:ImportPreviewSnapshot):ImportWriteSession{
  if(current!==pending||pending.state!=="pending")return current;
  const reference=pending.reference;
  if(!result||result.mode!=="apply"||result.campaign_id!==reference.campaign_id||result.plan.plan_sha256!==reference.plan_sha256||
    result.observed_at<snapshot.result.observed_at||!result.receipt||result.receipt.applied_count!==reference.selected_count||
    canonicalImportPlan(result.plan)!==canonicalImportPlan(snapshot.result.plan))return {state:"uncertain",reference};
  return {state:"verified",reference,observed_at:result.observed_at,receipt:result.receipt};
}
export function dismissVerifiedImport(state:ImportWriteSession,acknowledged:boolean):ImportWriteSession{
  return state.state==="verified"&&acknowledged===true?{state:"idle"}:state;
}

export type ImportRecoveryRequest=Omit<ImportWriteReference,"selected_count">;
export const importObservationStates=["matching","unchanged","conflicting","absent"] as const;
export type ImportObservationState=typeof importObservationStates[number];
export type ImportObservation={source_id:string;state:ImportObservationState;record:{entry_sha256:string;stored_sha256:string;first_seen:number;last_seen:number;linked:boolean}|null};
export type ImportRecoveryResult={reference:ImportRecoveryRequest;observed_at:number;items:ImportObservation[];counts:Record<ImportObservationState,number>};
export type ImportRecoverySession={state:"idle"}|{state:"checking";owner:ImportWriteSession;batches:ImportRecoveryRequest[]}|{state:"unavailable";owner:ImportWriteSession}|{state:"observed";owner:ImportWriteSession;results:ImportRecoveryResult[]};
export function validImportRecoveryRequest(v:unknown):v is ImportRecoveryRequest{
  if(!obj(v)||!exact(v,["campaign_id","provider","plan_sha256","file_sha256","items"])||!hex(v.campaign_id,32)||
    (v.provider!=="youtube"&&v.provider!=="twitch"&&v.provider!=="rss")||!hex(v.plan_sha256,64)||!hex(v.file_sha256,64)||
    !Array.isArray(v.items)||v.items.length<1||v.items.length>10)return false;
  const seen=new Set<string>();
  for(const row of v.items){
    if(!obj(row)||!exact(row,["source_id","entry_sha256","prior_sha256","prior_last_seen","already_linked"])||
       !text(row.source_id,256)||seen.has(row.source_id)||(v.provider==="rss"&&!hex(row.source_id,64))||
       !hex(row.entry_sha256,64)||typeof row.already_linked!=="boolean"||
       (row.prior_sha256===null?(row.prior_last_seen!==null||row.already_linked):(!hex(row.prior_sha256,64)||!int(row.prior_last_seen,0,epoch))))return false;
    seen.add(row.source_id);
  }
  return new TextEncoder().encode(JSON.stringify(v)).length<=16384;
}
function sameRecoveryRequest(a:ImportRecoveryRequest,b:ImportRecoveryRequest):boolean{
  return a.campaign_id===b.campaign_id&&a.provider===b.provider&&a.plan_sha256===b.plan_sha256&&a.file_sha256===b.file_sha256&&
    a.items.length===b.items.length&&a.items.every((x,i)=>{const y=b.items[i];return x.source_id===y.source_id&&x.entry_sha256===y.entry_sha256&&
      x.prior_sha256===y.prior_sha256&&x.prior_last_seen===y.prior_last_seen&&x.already_linked===y.already_linked;});
}
export function parseImportRecovery(v:unknown,r:ImportRecoveryRequest):ImportRecoveryResult{
  const negatives=["import_attempt_verified","absence_proves_failure","file_checked","metadata_written","media_acquired","network_contacted","permission_granted","publishing_enabled"];
  if(!validImportRecoveryRequest(r)||!obj(v)||!exact(v,["schema_version","reference","observed_at","items","counts","read_only","recorded_only","shared_metadata",...negatives])||
    v.schema_version!==1||v.read_only!==true||v.recorded_only!==true||v.shared_metadata!==true||!negatives.every(k=>v[k]===false)||
    !validImportRecoveryRequest(v.reference)||!sameRecoveryRequest(v.reference,r)||!int(v.observed_at,0,epoch)||
    !Array.isArray(v.items)||v.items.length!==r.items.length||!obj(v.counts)||!exact(v.counts,importObservationStates))throw Error("Invalid metadata recovery response");
  const items:ImportObservation[]=[],counts:Record<ImportObservationState,number>={matching:0,unchanged:0,conflicting:0,absent:0};
  for(let i=0;i<r.items.length;i++){
    const row=v.items[i],expected=r.items[i];
    if(!obj(row)||!exact(row,["source_id","state","record"])||row.source_id!==expected.source_id)throw Error("Invalid metadata recovery row");
    let record:ImportObservation["record"]=null,state:ImportObservationState="absent";
    if(row.record!==null){
      const a=row.record;
      if(!obj(a)||!exact(a,["entry_sha256","stored_sha256","first_seen","last_seen","linked"])||
        !hex(a.entry_sha256,64)||!hex(a.stored_sha256,64)||!int(a.first_seen,0,epoch)||!int(a.last_seen,a.first_seen,epoch)||typeof a.linked!=="boolean")throw Error("Invalid recorded metadata observation");
      record={entry_sha256:a.entry_sha256,stored_sha256:a.stored_sha256,first_seen:a.first_seen,last_seen:a.last_seen,linked:a.linked};
      state=a.linked&&a.entry_sha256===expected.entry_sha256&&(expected.prior_last_seen===null||a.last_seen>expected.prior_last_seen)?"matching":
        a.stored_sha256===expected.prior_sha256&&a.last_seen===expected.prior_last_seen&&a.linked===expected.already_linked?"unchanged":"conflicting";
    }
    if(row.state!==state)throw Error("Metadata recovery classification mismatch");
    counts[state]++;items.push({source_id:expected.source_id,state,record});
  }
  const reported=v.counts;
  if(!importObservationStates.every(k=>reported[k]===counts[k]))throw Error("Metadata recovery counts mismatch");
  return {reference:structuredClone(r),observed_at:v.observed_at,items,counts};
}
export function beginImportRecovery(owner:ImportWriteSession,previous:ImportRecoverySession):ImportRecoverySession|null{
  if(owner.state!=="uncertain"||previous.state==="checking")return null;
  const {selected_count,items,...scope}=owner.reference;
  if(!int(selected_count,1,100)||items.length!==selected_count||new Set(items.map(i=>i.source_id)).size!==items.length)return null;
  const batches:ImportRecoveryRequest[]=[];
  for(let i=0;i<items.length;i+=10){
    const batch={...scope,items:structuredClone(items.slice(i,i+10))};
    if(!validImportRecoveryRequest(batch))return null;
    batches.push(batch);
  }
  return {state:"checking",owner,batches};
}
function completeRecoveryResults(batches:ImportRecoveryRequest[],results:ImportRecoveryResult[]|null):results is ImportRecoveryResult[]{
  return Array.isArray(results)&&results.length===batches.length&&batches.every((batch,i)=>{
    const result=results[i];
    return !!result&&validImportRecoveryRequest(result.reference)&&sameRecoveryRequest(result.reference,batch);
  });
}
export function settleImportRecovery(owner:ImportWriteSession,current:ImportRecoverySession,checking:ImportRecoverySession,results:ImportRecoveryResult[]|null):ImportRecoverySession{
  if(current!==checking||checking.state!=="checking"||owner!==checking.owner||owner.state!=="uncertain")return current;
  if(!completeRecoveryResults(checking.batches,results))
    return {state:"unavailable",owner};
  return {state:"observed",owner,results};
}
export function dismissImportSession(owner:ImportWriteSession,recovery:ImportRecoverySession,acknowledged:boolean):ImportWriteSession{
  if(owner.state==="verified")return dismissVerifiedImport(owner,acknowledged);
  if(owner.state!=="uncertain"||recovery.state!=="observed"||recovery.owner!==owner||acknowledged!==true)return owner;
  const expected=beginImportRecovery(owner,{state:"idle"});
  return expected?.state==="checking"&&completeRecoveryResults(expected.batches,recovery.results)?{state:"idle"}:owner;
}
