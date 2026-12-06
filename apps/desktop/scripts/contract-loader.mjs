// Isolated self-contained contract modules only. The explicit Node mode runs
// the same assertions without a TypeScript compiler; it does not typecheck.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";

export async function loadContract(url){
  const mode=process.env.CLIPLARD_CONTRACT_MODE??"compiler";
  if(mode==="node-strip"){
    if(Number(process.versions.node.split(".")[0])<24)throw Error("Node contract mode requires Node 24+");
    return await import(url.href);
  }
  if(mode!=="compiler")throw Error("Invalid contract execution mode");
  const {default:ts}=await import("./typescript-loader.mjs");
  const source=readFileSync(url,"utf8");
  const compiled=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,
    module:ts.ModuleKind.ES2022},reportDiagnostics:true});
  assert.deepEqual(compiled.diagnostics,[]);
  return await import("data:text/javascript;base64,"+Buffer.from(compiled.outputText).toString("base64"));
}
