import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {parseClipReferences:P,usableClipReferences:U,usableBrandingReference:B}=await loadContract(new URL("../src/clipReferenceContract.ts",import.meta.url));
const a="a".repeat(32),b="b".repeat(32),digest="c".repeat(64);
const head={revision:2,sha256:digest,created_at:10};
const value={schema_version:2,campaign_id:a,candidate_id:b,observed_at:20,candidate_state:"approved",timeline:head,
 caption:{...head,approved_at:15},branding:[],branding_truncated:false,read_only:true,payload_integrity_checked:false,current_eligibility_checked:false,
 source_bytes_checked:false,rendering_enabled:false,launch_authorized:false,publishing_enabled:false};
const parsed=P(value,a,b);
assert.deepEqual(U(parsed,a,b,"composition"),{timeline:head,caption:value.caption});
assert.equal(U(parsed,a,b,"timeline").caption,null);
assert.deepEqual(U(parsed,a,b,"export"),{timeline:null,caption:null});
assert.deepEqual(U(parsed,b,b,"composition"),{timeline:null,caption:null});
assert.equal(U(P({...value,caption:{...head,approved_at:null}},a,b),a,b,"composition").caption,null);
assert.deepEqual(U(P({...value,candidate_state:"pending"},a,b),a,b,"composition"),{timeline:null,caption:null});
assert.deepEqual(U(P({...value,timeline:null,caption:null},a,b),a,b,"composition"),{timeline:null,caption:null});
for(const bad of [{...value,campaign_id:b},{...value,candidate_id:a},{...value,extra:"private path"},{...value,read_only:false},
 {...value,candidate_state:"ready"},{...value,observed_at:21.5},{...value,timeline:{...head,revision:0}},
 {...value,timeline:{...head,sha256:"bad"}},{...value,timeline:{...head,created_at:21}},
 {...value,timeline:{...head,payload:"raw"}},{...value,caption:{...head,approved_at:9}},
 {...value,caption:{...head,approved_at:21}}])assert.throws(()=>P(bad,a,b));
for(const k of ["payload_integrity_checked","current_eligibility_checked","source_bytes_checked","rendering_enabled","launch_authorized","publishing_enabled"]){
 assert.throws(()=>P({...value,[k]:true},a,b));
}
const brand={template_id:a,...head};
const branded=P({...value,branding:[brand]},a,b);
assert.deepEqual(B(branded,a,b,"composition",a),brand);
assert.equal(B(branded,a,b,"timeline",a),null);
assert.equal(B(branded,b,b,"composition",a),null);
assert.equal(B(branded,a,b,"composition",b),null);
assert.equal(B(P({...value,candidate_state:"rejected",branding:[brand]},a,b),a,b,"composition",a),null);
const many=Array.from({length:25},(_,i)=>({...head,template_id:i.toString(16).padStart(32,"0")}));
assert.equal(P({...value,branding:many,branding_truncated:true},a,b).branding.length,25);
for(const bad of [
 {...value,schema_version:1},{...value,branding:[brand,brand]},
 {...value,branding:[{...brand,template_id:b},brand]},
 {...value,branding:[{...brand,logo_path:"private"}]},
 {...value,branding:[{...brand,revision:10001}]},
 {...value,branding:[{...brand,sha256:"wrong"}]},
 {...value,branding:[brand],branding_truncated:true},
 {...value,branding:[...many,brand]},{...value,branding_truncated:"yes"}
])assert.throws(()=>P(bad,a,b));
console.log("40 recorded clip reference assertions passed");
