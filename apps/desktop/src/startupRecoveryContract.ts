// Isolated future journal startup gate. Never grants permission to execute a mutation.
export const recoveryKinds=["draft","reservation","metadata","subtitle","subtitleExport","timeline","caption","branding","learning","metadataImport"] as const;
export type RecoveryKind=typeof recoveryKinds[number];
export type StartupRecoveryInventory=Record<RecoveryKind,0|1>;
export type StartupRecoveryGate={state:"loading"|"unavailable"}|{state:"observed";inventory:StartupRecoveryInventory};
const object=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const exact=(v:Record<string,unknown>,keys:readonly string[])=>Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export function parseStartupRecoveryInventory(v:unknown):StartupRecoveryInventory{
  if(!object(v)||!exact(v,["schema_version","journal_initialized","complete_inventory_checked","read_only","write_authorized","retry_authorized","publishing_enabled","inventory"])||
    v.schema_version!==1||v.journal_initialized!==true||v.complete_inventory_checked!==true||v.read_only!==true||
    v.write_authorized!==false||v.retry_authorized!==false||v.publishing_enabled!==false||!object(v.inventory)||!exact(v.inventory,recoveryKinds))
    throw Error("Journal startup inventory unavailable");
  const counts={} as StartupRecoveryInventory;
  for(const kind of recoveryKinds){
    const n=v.inventory[kind];
    if(n!==0&&n!==1)throw Error("Invalid unresolved journal count");
    counts[kind]=n;
  }
  return counts;
}
export function observeStartupRecovery(v:unknown):StartupRecoveryGate{
  try{return {state:"observed",inventory:parseStartupRecoveryInventory(v)};}
  catch{return {state:"unavailable"};}
}
// A false return only removes this specific barrier; all normal write checks still apply.
export function startupRecoveryBlocks(gate:StartupRecoveryGate,kind:RecoveryKind):boolean{
  if(gate.state!=="observed"||!recoveryKinds.includes(kind)||!object(gate.inventory)||!exact(gate.inventory,recoveryKinds))return true;
  if(!recoveryKinds.every(k=>gate.inventory[k]===0||gate.inventory[k]===1))return true;
  return gate.inventory[kind]!==0;
}
