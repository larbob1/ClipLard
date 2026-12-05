import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import ts from "./typescript-loader.mjs";
const source=readFileSync(new URL("../src/queueContract.ts",import.meta.url),"utf8");
const compiled=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ES2022},reportDiagnostics:true});
assert.deepEqual(compiled.diagnostics,[]);
const {parseQueueInspection:P}=await import("data:text/javascript;base64,"+Buffer.from(compiled.outputText).toString("base64"));
const id='a'.repeat(32),item={id:'b'.repeat(32),kind:'transcribe',priority:50,attempts:0,automatic:false,required_device:'cpu',reasons:[],status:'eligible_to_check'};
const base={schema_version:1,campaign_id:id,page:0,page_size:25,total:1,kind:'all',device:'cpu',items:[item],read_only:true,permission_verified:false,resource_admission_verified:false,launch_authorized:false,publishing_enabled:false};
let assertions=0;
const ok=(v,p=0,k='all',d='cpu')=>{assert.deepEqual(P(v,id,p,k,d),v);assertions++;};
const bad=(v,p=0,k='all',d='cpu')=>{assert.throws(()=>P(v,id,p,k,d),/Invalid|Inconsistent/);assertions++;};
const row=(patch)=>({...base,items:[{...item,...patch}]});
ok(base);ok({...base,total:0,items:[]});ok({...base,device:null},0,'all','all');
ok(row({required_device:'cuda',reasons:['device_mismatch'],status:'blocked'}));
ok(row({required_device:null,reasons:['request_or_policy_invalid'],status:'blocked'}));
ok(row({attempts:3,reasons:['attempt_limit'],status:'blocked'}));
ok(row({kind:'render',automatic:true,reasons:['render_policy_changed'],status:'blocked'}));
ok(row({automatic:true,reasons:['automatic_campaign_manual','automatic_policy_disabled'],status:'blocked'}));
ok({...base,page:1,total:26},99);
for(const patch of [{schema_version:2},{campaign_id:'f'.repeat(32)},{page:1},{page_size:26},{total:2},{kind:'render'},{device:'cuda'},
  {read_only:false},{permission_verified:true},{resource_admission_verified:true},{launch_authorized:true},{publishing_enabled:true},
  {total:Number.MAX_SAFE_INTEGER+1},{items:[]},{items:null},{private_path:'/private/source.mp4'}])bad({...base,...patch});
for(const patch of [{id:'bad'},{priority:101},{priority:NaN},{attempts:4},{attempts:3},{automatic:'false'},
  {required_device:'gpu'},{required_device:'cuda'},{required_device:null},{reasons:['unknown'],status:'blocked'},
  {reasons:['campaign_paused','campaign_paused'],status:'blocked'},{reasons:[['campaign_paused']],status:'blocked'},
  {reasons:['campaign_paused']},{status:'blocked'},{reasons:['automatic_policy_disabled'],status:'blocked'},
  {automatic:true,reasons:['render_policy_changed'],status:'blocked'},
  {kind:'render',automatic:true,reasons:['render_policy_changed','automatic_policy_disabled'],status:'blocked'},
  {request_json:'private'}])bad(row(patch));
bad({...base,total:2,items:[item,item]});
bad({...base,total:2,items:[item,{...item,id:'c'.repeat(32),priority:51}]});
bad({...base,total:2,items:[item,{...item,id:'c'.repeat(32),reasons:['campaign_paused'],status:'blocked'}]});
bad(base,40001);bad(base,0,'render');bad(base,0,'all','gpu');
console.log(`${assertions} queue contract assertions passed`);
