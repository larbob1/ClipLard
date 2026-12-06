import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {parseSetupDiagnostics}=await loadContract(new URL("../src/setupContract.ts",import.meta.url));
const definitions=[
 ["cli",["current_python_minimum"],["actual_cli_workflow_and_database_compatibility"]],
 ["desktop_launch",["target_platform","configured_interpreter","configured_data_directory"],["configured_interpreter_execution","trusted_data_directory_isolation_and_writability","native_desktop_launch"]],
 ["desktop_build",["target_platform","node","npm","rustc","cargo"],["dependency_resolution_and_lockfiles","platform_native_libraries","frontend_and_rust_compilation"]],
 ["media_processing",["ffmpeg","ffprobe"],["tool_identity_and_versions","native_codec_and_fixture_validation"]],
 ["local_transcription",["faster-whisper","ctranslate2","av"],["configured_runtime_identity","local_model_assets","actual_inference_and_resource_acceptance"]]
];
const report={schema_version:1,desktop_interpreter_configuration:"file_detected",
 desktop_data_directory_configuration:"directory_detected",desktop_launch_configuration_detected:true,
 prerequisite_groups:definitions.map(([group,checks,remaining_validation])=>({
 group,checks:checks.map(check=>({check,state:"detected",guidance:null})),remaining_validation,status:"detected",runtime_verified:false
}))};
for(const k of ["desktop_build_verified","tool_versions_verified","interpreter_identity_verified","native_dependencies_verified",
 "model_assets_verified","gpu_runtime_verified","desktop_data_directory_isolation_verified","network_access_performed",
 "subprocesses_launched","database_opened","installation_performed","publishing_enabled"])report[k]=false;
assert.equal(parseSetupDiagnostics(report).groups.length,5);
const bad=structuredClone(report);
bad.prerequisite_groups[3].checks[0].state="unknown";
bad.prerequisite_groups[3].checks[0].guidance="PRIVATE";
bad.prerequisite_groups[3].status="unknown";
assert.equal(parseSetupDiagnostics(bad).groups[3].status,"unknown");
assert(!JSON.stringify(parseSetupDiagnostics(bad)).includes("PRIVATE"));
for(const mutate of [
 v=>v.publishing_enabled=true,
 v=>v.prerequisite_groups[0].runtime_verified=true,
 v=>v.prerequisite_groups.reverse(),
 v=>v.prerequisite_groups[0].checks.push({}),
 v=>v.prerequisite_groups[0].checks[0].state=["detected"],
 v=>v.prerequisite_groups[0].status="unknown",
 v=>v.prerequisite_groups[0].remaining_validation=["PRIVATE"],
 v=>v.prerequisite_groups[0].checks[0].guidance="unexpected",
 v=>delete v.database_opened
]){
 const v=structuredClone(report);mutate(v);assert.throws(()=>parseSetupDiagnostics(v));
}
// Every fixed reason is accepted only with its matching projected group state.
for(const [field,index,positive,reasons] of [
 ["desktop_interpreter_configuration",1,"file_detected",["not_configured","not_absolute","not_windows_executable","file_not_detected","unknown","file_detected"]],
 ["desktop_data_directory_configuration",2,"directory_detected",["not_configured","not_absolute","link_or_junction","not_directory","filesystem_root","directory_not_detected","unknown","directory_detected"]]
]){
 for(const value of reasons){
  const v=structuredClone(report);
  v[field]=value;
  const launch=v.prerequisite_groups[1];
  const state=value===positive?"detected":value==="unknown"?"unknown":"not_detected";
  launch.checks[index].state=state;
  launch.checks[index].guidance=state==="detected"?null:"PRIVATE";
  launch.status=state==="detected"?"detected":state==="unknown"?"unknown":"attention_required";
  v.desktop_launch_configuration_detected=state==="detected";
  const parsed=parseSetupDiagnostics(v);
  assert.equal(parsed[index===1?"interpreter":"directory"],value);
  assert(!JSON.stringify(parsed).includes("PRIVATE"));
  v.desktop_launch_configuration_detected=!v.desktop_launch_configuration_detected;
  assert.throws(()=>parseSetupDiagnostics(v));
 }
 const malformed=structuredClone(report);malformed[field]="/PRIVATE/path";
 assert.throws(()=>parseSetupDiagnostics(malformed));
 const inconsistent=structuredClone(report);inconsistent[field]="unknown";
 assert.throws(()=>parseSetupDiagnostics(inconsistent));
}
console.log("Setup diagnostic contract assertions passed; no native build.");
