// Project only fixed diagnostic fields. Never expose raw metadata, paths or backend prose.
const definitions=[
  {group:"cli",checks:["current_python_minimum"],remaining:["actual_cli_workflow_and_database_compatibility"]},
  {group:"desktop_launch",checks:["target_platform","configured_interpreter","configured_data_directory"],
    remaining:["configured_interpreter_execution","trusted_data_directory_isolation_and_writability","native_desktop_launch"]},
  {group:"desktop_build",checks:["target_platform","node","npm","rustc","cargo"],
    remaining:["dependency_resolution_and_lockfiles","platform_native_libraries","frontend_and_rust_compilation"]},
  {group:"media_processing",checks:["ffmpeg","ffprobe"],remaining:["tool_identity_and_versions","native_codec_and_fixture_validation"]},
  {group:"local_transcription",checks:["faster-whisper","ctranslate2","av"],
    remaining:["configured_runtime_identity","local_model_assets","actual_inference_and_resource_acceptance"]}
] as const;
type State="detected"|"not_detected"|"unknown";
type Status="detected"|"attention_required"|"unknown";
const interpreterReasons=["not_configured","not_absolute","not_windows_executable","file_detected","file_not_detected","unknown"] as const;
const directoryReasons=["not_configured","not_absolute","link_or_junction","not_directory","filesystem_root","directory_not_detected","directory_detected","unknown"] as const;
type InterpreterReason=typeof interpreterReasons[number];
type DirectoryReason=typeof directoryReasons[number];
function reason<T extends string>(value:unknown,allowed:readonly T[]):T{
  if(typeof value!=="string"||!allowed.some(v=>v===value))throw Error("Invalid launch configuration");
  return value as T;
}
function configurationState(value:string,positive:string):State{
  return value===positive?"detected":value==="unknown"?"unknown":"not_detected";
}
export type SetupDiagnostics={interpreter:InterpreterReason;directory:DirectoryReason;groups:{group:string;status:Status;checks:{check:string;state:State}[];
  remaining:string[]}[]};
function object(v:unknown):Record<string,unknown>{
  if(typeof v!=="object"||v===null||Array.isArray(v))throw Error("Invalid setup diagnostic");
  return v as Record<string,unknown>;
}
function exact(v:Record<string,unknown>,keys:string[]){
  if(Object.keys(v).length!==keys.length||!keys.every(k=>Object.hasOwn(v,k)))throw Error("Invalid setup fields");
}
function state(v:unknown):State{
  if(v==="detected"||v==="not_detected"||v==="unknown")return v;
  throw Error("Invalid prerequisite state");
}
export function parseSetupDiagnostics(value:unknown):SetupDiagnostics{
  const r=object(value);
  if(r.schema_version!==1||!["desktop_build_verified","tool_versions_verified","interpreter_identity_verified",
    "native_dependencies_verified","model_assets_verified","gpu_runtime_verified","desktop_data_directory_isolation_verified",
    "network_access_performed","subprocesses_launched","database_opened","installation_performed","publishing_enabled"
  ].every(k=>r[k]===false))throw Error("Invalid setup authority");
  if(!Array.isArray(r.prerequisite_groups)||r.prerequisite_groups.length!==definitions.length)
    throw Error("Invalid setup groups");
  const raw=r.prerequisite_groups as unknown[];
  const groups=definitions.map((d,i)=>{
    const g=object(raw[i]);
    exact(g,["group","status","checks","runtime_verified","remaining_validation"]);
    if(g.group!==d.group||g.runtime_verified!==false||!Array.isArray(g.checks)||g.checks.length!==d.checks.length
      ||!Array.isArray(g.remaining_validation)||g.remaining_validation.length!==d.remaining.length
      ||!d.remaining.every((v,j)=>(g.remaining_validation as unknown[])[j]===v))
      throw Error("Invalid setup group");
    const rows=g.checks as unknown[];
    const checks=d.checks.map((name,j)=>{
      const c=object(rows[j]);exact(c,["check","state","guidance"]);
      const s=state(c.state);
      if(c.check!==name||(s==="detected"?c.guidance!==null:
        typeof c.guidance!=="string"||c.guidance.length===0||c.guidance.length>300||/[\x00-\x1f\x7f]/.test(c.guidance)))
        throw Error("Invalid setup check");
      return {check:name,state:s};
    });
    const status:Status=checks.some(c=>c.state==="not_detected")?"attention_required":
      checks.some(c=>c.state==="unknown")?"unknown":"detected";
    if(g.status!==status)throw Error("Inconsistent setup status");
    return {group:d.group,status,checks,remaining:[...d.remaining]};
  });
  const interpreter=reason(r.desktop_interpreter_configuration,interpreterReasons);
  const directory=reason(r.desktop_data_directory_configuration,directoryReasons);
  if(groups[1].checks[1].state!==configurationState(interpreter,"file_detected")
    ||groups[1].checks[2].state!==configurationState(directory,"directory_detected")
    ||r.desktop_launch_configuration_detected!==(interpreter==="file_detected"&&directory==="directory_detected"))
    throw Error("Inconsistent launch configuration");
  return {groups,interpreter,directory};
}
