// Source-only validation using an already installed compiler. No package installs,
// shell execution, native IPC, Vite, real accounts, or user database access.
import {spawnSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import ts from "./typescript-loader.mjs";

const scripts=[
  "check-source.mjs",
  "check-backend-types.mjs",
  "test-cost-contract.mjs",
  "test-review-contract.mjs",
  "test-schedule-consistency.mjs",
  "test-clip-consistency.mjs",
  "test-queue-contract.mjs",
  "test-long-run-contract.mjs",
  "test-attempt-evidence-contract.mjs",
  "test-long-highlight-contract.mjs",
  "test-highlight-timeline.mjs"
];
const results=[];
console.log(JSON.stringify({node_version:process.versions.node,compiler_version:ts.version,
  validation_scope:"source_and_isolated_contracts",suite_count:scripts.length}));
for(const script of scripts){
  console.log("Running "+script);
  const result=spawnSync(process.execPath,[fileURLToPath(new URL(script,import.meta.url))],
    {stdio:"inherit",timeout:120000,shell:false,windowsHide:true});
  const passed=result.status===0&&!result.error&&!result.signal;
  results.push({script,status:passed?"passed":"failed",exit_code:result.status,
    signal:result.signal??null,launch_error:result.error?.code??null});
}
const passed=results.filter(r=>r.status==="passed").length;
console.log(JSON.stringify({node_version:process.versions.node,compiler_version:ts.version,
  results,passed,failed:results.length-passed,react_typecheck_performed:false,
  real_tauri_types_checked:false,native_build_performed:false,installation_performed:false},null,2));
if(passed!==results.length)process.exitCode=1;
