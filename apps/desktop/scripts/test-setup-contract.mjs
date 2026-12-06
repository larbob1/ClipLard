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
const report={schema_version:1,prerequisite_groups:definitions.map(([group,checks,remaining_validation])=>({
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
console.log("Setup diagnostic contract assertions passed; no native build.");
