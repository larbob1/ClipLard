// Recorded external metadata only; no eligibility, download, or deletion decisions.
export type MetadataProvider="youtube"|"twitch"|"rss";
export type MetadataLibraryScope={campaign_id:string;provider:MetadataProvider|"all"};
export type MetadataInventoryRequest=MetadataLibraryScope&{mode:"inventory";page:number;creator:string;search:string};
export type MetadataRetentionRequest=MetadataLibraryScope&{mode:"retention";before:number};
export type MetadataLibraryRequest=MetadataInventoryRequest|MetadataRetentionRequest;
export type MetadataLibraryItem={provider:MetadataProvider;source_id:string;creator_id:string;title:string;title_truncated:boolean;duration_seconds:number|null;first_seen:number;last_seen:number;rights_status:"unverified"};
export type MetadataInventory={selection:MetadataInventoryRequest;observed_at:number;page:number;page_size:25;page_limit:40000;total:number;browsing_limited:boolean;items:MetadataLibraryItem[]};
export type MetadataRetention={selection:MetadataRetentionRequest;observed_at:number;providers:{provider:MetadataProvider;stale_links:number;shared_records:number}[];stale_links:number;shared_records:number;deleted:0};
export type MetadataLibraryResult=MetadataInventory|MetadataRetention;
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const text=(v:unknown,n:number,required=false):v is string=>typeof v==="string"&&(!required||!!v.trim())&&Array.from(v).length<=n&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v);
const provider=(v:unknown):v is MetadataProvider=>v==="youtube"||v==="twitch"||v==="rss";
const epoch=4102444800,max=Number.MAX_SAFE_INTEGER;
export function validMetadataLibraryRequest(v:unknown):v is MetadataLibraryRequest{
  if(!obj(v)||typeof v.campaign_id!=="string"||v.campaign_id.length!==32||/[^0-9a-f]/.test(v.campaign_id)||
     !(v.provider==="all"||provider(v.provider)))return false;
  const fields=["mode","campaign_id","provider"];
  if(v.mode==="inventory"){
    if(!exact(v,[...fields,"page","creator","search"])||!int(v.page,0,40000)||!text(v.creator,512)||!text(v.search,100))return false;
  }else if(v.mode==="retention"){
    if(!exact(v,[...fields,"before"])||!int(v.before,0,epoch))return false;
  }else return false;
  return new TextEncoder().encode(JSON.stringify(v)).length<=8192;
}
export function sameMetadataLibraryRequest(a:MetadataLibraryRequest,b:MetadataLibraryRequest):boolean{
  return a.campaign_id===b.campaign_id&&a.provider===b.provider&&
    (a.mode==="inventory"&&b.mode==="inventory"&&a.page===b.page&&a.creator===b.creator&&a.search===b.search||
     a.mode==="retention"&&b.mode==="retention"&&a.before===b.before);
}
// SQLite BINARY ordering compares UTF-8 bytes; scalar order is equivalent
// for validated strings, unlike JavaScript UTF-16 comparison of astral text.
function compareText(a:string,b:string):number{
  const aa=Array.from(a),bb=Array.from(b);
  for(let i=0;i<Math.min(aa.length,bb.length);i++){
    const n=aa[i].codePointAt(0)!-bb[i].codePointAt(0)!;if(n!==0)return n;
  }
  return aa.length-bb.length;
}
export function parseMetadataLibrary(v:unknown,r:MetadataLibraryRequest):MetadataLibraryResult{
  const flags=["metadata_written","deletion_performed","network_contacted","media_acquired","permission_granted","publishing_enabled"];
  if(!validMetadataLibraryRequest(r)||!obj(v)||!exact(v,["schema_version","selection","observed_at","data","read_only","recorded_only","shared_metadata",...flags])||
    v.schema_version!==1||v.read_only!==true||v.recorded_only!==true||v.shared_metadata!==true||!flags.every(k=>v[k]===false)||
    !validMetadataLibraryRequest(v.selection)||!sameMetadataLibraryRequest(v.selection,r)||!int(v.observed_at,0,epoch)||!obj(v.data))throw Error("Invalid metadata library response");
  const d=v.data;
  if(r.mode==="inventory"){
    if(!exact(d,["page","page_size","total","page_limit","browsing_limited","items"])||d.page_size!==25||d.page_limit!==40000||
      !int(d.total,0,max)||!int(d.page,0,40000)||d.page!==Math.min(r.page,Math.max(0,Math.floor((d.total-1)/25)))||
      d.browsing_limited!==(d.total>1000025)||!Array.isArray(d.items)||d.items.length!==Math.min(25,Math.max(0,d.total-d.page*25)))throw Error("Invalid metadata inventory page");
    const items:MetadataLibraryItem[]=[],seen=new Set<string>();
    for(const x of d.items){
      if(!obj(x)||!exact(x,["provider","source_id","creator_id","title","title_truncated","duration_seconds","first_seen","last_seen","rights_status"])||
        !provider(x.provider)||(r.provider!=="all"&&x.provider!==r.provider)||!text(x.source_id,512,true)||!text(x.creator_id,512,true)||
        (r.creator!==""&&x.creator_id!==r.creator)||!text(x.title,300,true)||typeof x.title_truncated!=="boolean"||
        (x.title_truncated&&Array.from(x.title).length!==300)||!(x.duration_seconds===null||int(x.duration_seconds,0,1000000000000))||
        !int(x.first_seen,0,epoch)||!int(x.last_seen,x.first_seen,epoch)||x.rights_status!=="unverified")throw Error("Invalid recorded metadata item");
      const identity=x.provider+":"+x.source_id,prior=items[items.length-1];
      if(seen.has(identity)||prior&&(prior.last_seen<x.last_seen||prior.last_seen===x.last_seen&&
        (prior.provider>x.provider||prior.provider===x.provider&&compareText(prior.source_id,x.source_id)>=0)))throw Error("Invalid metadata ordering");
      seen.add(identity);
      items.push({provider:x.provider,source_id:x.source_id,creator_id:x.creator_id,title:x.title,title_truncated:x.title_truncated,
        duration_seconds:x.duration_seconds,first_seen:x.first_seen,last_seen:x.last_seen,rights_status:"unverified"});
    }
    // Search is performed by SQLite against the full recorded title or exact
    // source ID. The displayed title can be truncated; do not infer matches
    // independently using a different case-folding implementation.
    return {selection:{...r},observed_at:v.observed_at,page:d.page,page_size:25,page_limit:40000,total:d.total,browsing_limited:d.browsing_limited,items};
  }
  if(r.before>v.observed_at||!exact(d,["providers","stale_links","shared_records","deleted"])||d.deleted!==0||
    !int(d.stale_links,0,max)||!int(d.shared_records,0,d.stale_links)||!Array.isArray(d.providers)||d.providers.length>3)throw Error("Invalid retention preview");
  const providers:MetadataRetention["providers"]=[];
  let total=0,shared=0;
  for(const x of d.providers){
    if(!obj(x)||!exact(x,["provider","stale_links","shared_records"])||!provider(x.provider)||
      (r.provider!=="all"&&x.provider!==r.provider)||!int(x.stale_links,1,max)||!int(x.shared_records,0,x.stale_links)||
      providers.length>0&&providers[providers.length-1].provider>=x.provider)throw Error("Invalid retention provider row");
    total+=x.stale_links;shared+=x.shared_records;
    if(!Number.isSafeInteger(total)||!Number.isSafeInteger(shared))throw Error("Retention counts exceed safe range");
    providers.push({provider:x.provider,stale_links:x.stale_links,shared_records:x.shared_records});
  }
  if(total!==d.stale_links||shared!==d.shared_records)throw Error("Inconsistent retention totals");
  return {selection:{...r},observed_at:v.observed_at,providers,stale_links:total,shared_records:shared,deleted:0};
}

export function metadataCutoffUtc(value:string):number|null{
  if(!/^\d{4}-\d{2}-\d{2}$/.test(value))return null;
  const ms=Date.parse(value+"T00:00:00.000Z");
  if(!Number.isFinite(ms)||ms<0||ms>epoch*1000||new Date(ms).toISOString().slice(0,10)!==value)return null;
  return ms/1000;
}
export function visibleMetadataInventory(result:MetadataInventory|null,request:MetadataInventoryRequest,available:boolean):MetadataInventory|null{
  return available&&result&&validMetadataLibraryRequest(request)&&sameMetadataLibraryRequest(result.selection,request)?result:null;
}
export function visibleMetadataRetention(result:MetadataRetention|null,request:MetadataRetentionRequest,available:boolean):MetadataRetention|null{
  return available&&result&&validMetadataLibraryRequest(request)&&sameMetadataLibraryRequest(result.selection,request)?result:null;
}
export function metadataPageNavigation(result:MetadataInventory|null){
  return {previous:result!==null&&result.page>0,next:result!==null&&result.page<result.page_limit&&
    (result.page+1)*result.page_size<result.total};
}
