// Recorded metadata only. Logo bytes and paths never cross this boundary.
export type BrandingInventoryRequest={campaign_id:string;page:number};
export type BrandingFont="sans"|"serif"|"mono";
export type BrandingStyle="outline"|"box"|"word-highlight"|"word-pop";
export type BrandingLogo={sha256:string;width:number;height:number};
export type BrandingItem={template_id:string;revision:number;sha256:string;created_at:number;name:string;font:BrandingFont;color:string;caption_style:BrandingStyle;logo:BrandingLogo|null};
export type BrandingInventory={selection:BrandingInventoryRequest;observed_at:number;page:number;page_size:25;page_limit:40000;total:number;browsing_limited:boolean;items:BrandingItem[]};
const obj=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const int=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const hex=(v:unknown,n:number):v is string=>typeof v==="string"&&v.length===n&&!/[^0-9a-f]/.test(v);
export const validBrandingName=(v:unknown):v is string=>typeof v==="string"&&v.length>=1&&v.length<=64&&!!v.trim()&&!/[^A-Za-z0-9 _-]/.test(v);
export const validBrandingFont=(v:unknown):v is BrandingFont=>v==="sans"||v==="serif"||v==="mono";
export const validBrandingStyle=(v:unknown):v is BrandingStyle=>v==="outline"||v==="box"||v==="word-highlight"||v==="word-pop";
export const validBrandingColor=(v:unknown):v is string=>typeof v==="string"&&v.length===7&&v[0]==="#"&&!/[^0-9A-F]/.test(v.slice(1));
export function validBrandingInventoryRequest(v:unknown):v is BrandingInventoryRequest{
  return obj(v)&&exact(v,["campaign_id","page"])&&hex(v.campaign_id,32)&&int(v.page,0,40000);
}
export function parseBrandingInventory(v:unknown,r:BrandingInventoryRequest):BrandingInventory{
  const flags=["logo_bytes_checked","logo_paths_disclosed","revision_written","native_render_verified","rendering_enabled","publishing_enabled"];
  if(!validBrandingInventoryRequest(r)||!obj(v)||!exact(v,["schema_version","campaign_id","observed_at","page","page_size","page_limit","total","browsing_limited","items","read_only","recorded_only","recorded_payloads_checked",...flags])||
    v.schema_version!==1||v.campaign_id!==r.campaign_id||!int(v.observed_at,0,4102444800)||v.page_size!==25||v.page_limit!==40000||
    !int(v.total,0,Number.MAX_SAFE_INTEGER)||!int(v.page,0,40000)||v.page!==Math.min(r.page,Math.max(0,Math.floor((v.total-1)/25)))||
    v.browsing_limited!==(v.total>1000025)||!Array.isArray(v.items)||v.items.length!==Math.min(25,Math.max(0,v.total-v.page*25))||
    v.read_only!==true||v.recorded_only!==true||v.recorded_payloads_checked!==true||!flags.every(k=>v[k]===false))throw Error("Invalid branding inventory");
  const items:BrandingItem[]=[];
  for(const x of v.items){
    if(!obj(x)||!exact(x,["template_id","revision","sha256","created_at","name","font","color","caption_style","logo"])||
      !hex(x.template_id,32)||!int(x.revision,1,10000)||!hex(x.sha256,64)||!int(x.created_at,0,v.observed_at)||
      !validBrandingName(x.name)||!validBrandingFont(x.font)||!validBrandingColor(x.color)||!validBrandingStyle(x.caption_style)||
      (items.length>0&&items[items.length-1].template_id>=x.template_id))throw Error("Invalid recorded branding head");
    let logo:BrandingLogo|null=null;
    if(x.logo!==null){
      if(!obj(x.logo)||!exact(x.logo,["sha256","width","height"])||!hex(x.logo.sha256,64)||!int(x.logo.width,1,1024)||!int(x.logo.height,1,1024))throw Error("Invalid recorded logo metadata");
      logo={sha256:x.logo.sha256,width:x.logo.width,height:x.logo.height};
    }
    items.push({template_id:x.template_id,revision:x.revision,sha256:x.sha256,created_at:x.created_at,name:x.name,font:x.font,color:x.color,caption_style:x.caption_style,logo});
  }
  return {selection:{...r},observed_at:v.observed_at,page:v.page,page_size:25,page_limit:40000,total:v.total,browsing_limited:v.browsing_limited,items};
}
export function visibleBrandingInventory(result:BrandingInventory|null,request:BrandingInventoryRequest,available:boolean):BrandingInventory|null{
  return available&&result&&validBrandingInventoryRequest(request)&&result.selection.campaign_id===request.campaign_id&&result.selection.page===request.page?result:null;
}
export function brandingPageNavigation(result:BrandingInventory|null):{previous:boolean;next:boolean}{
  return {previous:!!result&&result.page>0,next:!!result&&result.page<result.page_limit&&(result.page+1)*result.page_size<result.total};
}
