// Strict projections of offline fixtures. No live account or authorization claims.
export const platforms=["youtube","instagram","facebook","tiktok","snapchat"] as const;
export type Platform=typeof platforms[number];
export type Account={id:string;platform:Platform;state:"disconnected"|"authorized"|"revoked";
  health:"disconnected"|"mock_ready"|"expired"|"revoked"|"clock_regressed";revision:number;
  updated_at:number;expires_at:number|null;simulated:true;eligibility_verified:false;publishing_enabled:false};
export type AccountChange={action:"create";platform:Platform;confirmed:true}|
  {action:"authorize"|"refresh"|"disconnect"|"revoke";id:string;revision:number;confirmed:true};
export type AccountSnapshot={accounts:Account[];as_of:number;capacity:100;simulated:true;publishing_enabled:false};
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.prototype.hasOwnProperty.call(v,k));
const integer=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const id=(v:unknown):v is string=>typeof v==="string"&&v.length===32&&/^[0-9a-f]+$/.test(v);
const platform=(v:unknown):v is Platform=>typeof v==="string"&&platforms.includes(v as Platform);
const maxNow=4102441200;
export function parseAccount(v:unknown):Account{
  if(!object(v)||!exact(v,["id","platform","state","health","revision","updated_at","expires_at","simulated","eligibility_verified","publishing_enabled"])||
    !id(v.id)||!platform(v.platform)||(v.state!=="disconnected"&&v.state!=="authorized"&&v.state!=="revoked")||
    !(v.health==="clock_regressed"||(v.state==="authorized"?(v.health==="expired"||v.health==="mock_ready"):v.health===v.state))||
    !integer(v.revision,1,1000000)||!integer(v.updated_at,0,4102444800)||
    (v.state==="authorized"?(!integer(v.expires_at,v.updated_at+1,4102444800)):v.expires_at!==null)||
    v.simulated!==true||v.eligibility_verified!==false||v.publishing_enabled!==false)throw Error("Invalid mock account record");
  return {id:v.id,platform:v.platform,state:v.state,health:v.health as Account["health"],revision:v.revision,
    updated_at:v.updated_at,expires_at:v.expires_at as number|null,simulated:true,eligibility_verified:false,publishing_enabled:false};
}
export function parseAccountSnapshot(v:unknown):AccountSnapshot{
  if(!object(v)||!exact(v,["schema_version","accounts","capabilities","capacity","as_of","simulated","publishing_enabled"])||
    v.schema_version!==1||v.capacity!==100||v.simulated!==true||v.publishing_enabled!==false||
    !integer(v.as_of,0,maxNow)||!Array.isArray(v.accounts)||v.accounts.length>100||
    !Array.isArray(v.capabilities)||v.capabilities.length!==platforms.length)throw Error("Invalid mock account inventory");
  const now=v.as_of;
  for(let i=0;i<platforms.length;i++){
    const c=v.capabilities[i];
    if(!object(c)||!exact(c,["platform","mock_authorization","mock_preview","live_connection","live_publication","eligibility_verified"])||
      c.platform!==platforms[i]||c.mock_authorization!==true||c.mock_preview!==true||c.live_connection!==false||c.live_publication!==false||
      c.eligibility_verified!==false)throw Error("Invalid mock capability record");
  }
  const accounts=v.accounts.map(parseAccount);
  const seen=new Set<string>();
  let prior="";
  for(const a of accounts){
    const key=a.platform+":"+a.id;
    const expected=now<a.updated_at?"clock_regressed":a.state==="authorized"?
      (a.expires_at!==null&&now>=a.expires_at?"expired":"mock_ready"):a.state;
    if(seen.has(a.id)||key<=prior||a.health!==expected)throw Error("Invalid mock account ordering or health");
    seen.add(a.id);prior=key;
  }
  return {accounts,as_of:now,capacity:100,simulated:true,publishing_enabled:false};
}
export function validAccountChange(v:unknown):v is AccountChange{
  if(!object(v)||v.confirmed!==true)return false;
  if(v.action==="create")return exact(v,["action","platform","confirmed"])&&platform(v.platform);
  return (v.action==="authorize"||v.action==="refresh"||v.action==="disconnect"||v.action==="revoke")&&
    exact(v,["action","id","revision","confirmed"])&&id(v.id)&&integer(v.revision,1,999999);
}
export function parseAccountChange(v:unknown,request:AccountChange):Account{
  if(!validAccountChange(request))throw Error("Invalid mock change selection");
  const a=parseAccount(v);
  const state=request.action==="create"||request.action==="disconnect"?"disconnected":request.action==="revoke"?"revoked":"authorized";
  if(a.state!==state||a.health!==(state==="authorized"?"mock_ready":state)||a.updated_at>maxNow||
    (state==="authorized"&&a.expires_at!==a.updated_at+3600)||
    (request.action==="create"?(a.platform!==request.platform||a.revision!==1):(a.id!==request.id||a.revision!==request.revision+1)))throw Error("Mock change unverified");
  return a;
}
export function canChangeAccount(a:Account,action:AccountChange["action"]):boolean{
  if(a.revision>=1000000||a.health==="clock_regressed")return false;
  return action==="authorize"?a.state==="disconnected":action==="refresh"||action==="disconnect"?a.state==="authorized":
    action==="revoke"?a.state!=="revoked":false;
}
