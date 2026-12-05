/** Reject coercible non-string IPC enum values. */
export function strictEnum(value:unknown,choices:readonly string[]):boolean{
  return typeof value==="string"&&choices.includes(value);
}
const record=(v:unknown):v is Record<string,unknown>=>typeof v==="object"&&v!==null&&!Array.isArray(v);
const integer=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0;
export function validPermissionRecord(v:unknown):boolean{
  if(!record(v)||typeof v.permission_exists!=="boolean"||typeof v.revoked!=="boolean"||typeof v.globally_revoked!=="boolean"||!record(v.review_summary))return false;
  const s=v.review_summary,c=s.campaign_counts,t=s.observed_at;
  if(!record(c)||!integer(t)||t>4102444800||!integer(s.campaign_total)||s.campaign_total<1)return false;
  const recorded=v.recorded_at,expires=v.expires_at;
  if(v.permission_exists?(!integer(recorded)||(expires!==null&&(!integer(expires)||expires<=recorded))):(recorded!==null||expires!==null||v.revoked))return false;
  const state=v.globally_revoked||v.revoked?"revoked":!integer(recorded)||recorded>t?"unverified":integer(expires)&&expires<=t?"expired":integer(expires)&&expires<=t+30*86400?"expiring":"recorded";
  return integer(c[state])&&c[state]>0;
}
export function validDiagnosticState(v:unknown,mode:"health"|"plans"|"retention"):boolean{
  if(!record(v)||typeof v.status!=="string")return false;
  const {status,reason,database_schema:schema}=v;
  if(status==="missing"&&(reason!=="database_missing"||schema!==null))return false;
  if(status==="incompatible"&&(reason!=="schema_version_mismatch"||!integer(schema)||schema===39))return false;
  if(status==="incomplete"&&typeof reason!=="string")return false;
  if(status==="complete"||status==="checks_passed"){
    if(schema!==39||reason!==null)return false;
  }
  if(mode!=="health"){
    const rows=mode==="plans"?v.plans:v.groups;
    return Array.isArray(rows)&&((status!=="missing"&&status!=="incompatible")||rows.length===0)&&(rows.length===0||schema===39);
  }
  if(!record(v.checks)||!Array.isArray(v.missing_expected_tables)||!Array.isArray(v.missing_expected_indexes))return false;
  const c=v.checks,keys=["schema_inventory","quick_check","foreign_keys"];
  if(Object.keys(c).length!==3||!keys.every(k=>strictEnum(c[k],["pass","fail","not_run"])))return false;
  const fail=keys.some(k=>c[k]==="fail"),allPass=keys.every(k=>c[k]==="pass"),ran=keys.some(k=>c[k]!=="not_run");
  if((status==="checks_passed")!==allPass||(status==="issues_detected")!==fail||ran&&schema!==39)return false;
  if((status==="missing"||status==="incompatible")&&ran)return false;
  if(c.schema_inventory==="not_run"&&(c.quick_check!=="not_run"||c.foreign_keys!=="not_run"))return false;
  if(c.quick_check==="not_run"&&c.foreign_keys!=="not_run")return false;
  const missing=v.missing_expected_tables.length+v.missing_expected_indexes.length,unexpected=v.unexpected_object_count,fk=v.foreign_key_issues_at_least;
  if(c.schema_inventory==="not_run"?(missing!==0||unexpected!==null):(!integer(unexpected)||unexpected>512||(c.schema_inventory==="pass")!==(missing===0&&unexpected===0)))return false;
  if(c.foreign_keys==="not_run"?fk!==null:(!integer(fk)||fk>100||(c.foreign_keys==="pass")!==(fk===0)))return false;
  const size=v.logical_database_bytes,free=v.freelist_bytes;
  if(size===null||free===null)return size===null&&free===null&&!ran;
  return integer(size)&&size>0&&size<=16*1024**3&&integer(free)&&free<=size&&schema===39;
}
