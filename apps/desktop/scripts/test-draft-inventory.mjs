import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {parseDraftInventory:P,selectedDraft:S,matchesDraftIdentity:M,validDraftInventorySelection:V,selectCalendarDraft:C,matchesCalendarDraft:D}=await loadContract(new URL("../src/draftInventoryContract.ts",import.meta.url));
const a="a".repeat(32),b="b".repeat(32),c="c".repeat(32);
const row={id:a,clip_id:b,account_id:c,platform:"youtube",created_at:20};
const value={schema_version:1,campaign_id:a,page:0,page_size:25,total:1,items:[row],read_only:true,simulated:true,payload_integrity_checked:false,local_eligibility_checked:false,account_readiness_checked:false,publication_permission_verified:false,publishing_enabled:false};
const parsed=P(value,a,0);
assert.deepEqual(S(parsed,a,a),row);
assert.equal(S(parsed,b,a),null);
assert.equal(S(parsed,a,b),null);
assert.equal(S(null,a,a),null);
assert.deepEqual(P(value,a,39),parsed);
assert.equal(M(row,{...row}),true);
for(const [k,v] of [["id",b],["clip_id",a],["account_id",a],["platform","tiktok"],["created_at",21]])assert.equal(M(row,{...row,[k]:v}),false);
for(const page of [-1,40,1.5,NaN,true])assert.equal(V(a,page),false);
assert.equal(V(a,39),true);
assert.equal(V("bad",0),false);
for(const bad of [{...value,total:1001},{...value,total:2},{...value,page:1},{...value,campaign_id:b},{...value,extra:"private"},
 {...value,items:[{...row,description:"unexpected"}]},{...value,items:[{...row,platform:"unknown"}]},
 {...value,items:[{...row,created_at:4102444801}]},{...value,items:[{...row,id:"bad"}]},
 {...value,total:2,items:[row,row]},{...value,total:2,items:[{...row,id:b},row]},
 {...value,total:2,items:[row,{...row,id:b,created_at:21}]}])assert.throws(()=>P(bad,a,0));
for(const flag of ["payload_integrity_checked","local_eligibility_checked","account_readiness_checked","publication_permission_verified","publishing_enabled"])assert.throws(()=>P({...value,[flag]:true},a,0));
assert.equal(P({...value,total:0,items:[]},a,39).items.length,0);
assert.equal(P({...value,total:26,page:1},a,1).page,1);
console.log("37 draft inventory assertions passed");

const calendar=[{draft_id:a,state:"future",platform:"youtube"},{draft_id:null,state:"invalid_record"}];
const pinned=C(b,calendar,a);
assert.deepEqual(pinned,{campaign_id:b,id:a,platform:"youtube"});
assert.equal(C(b,calendar,c),null);
assert.equal(C("bad",calendar,a),null);
assert.equal(C(b,[{draft_id:a,state:"invalid_record",platform:"youtube"}],a),null);
assert.equal(C(b,[{draft_id:a,state:"future",platform:"unknown"}],a),null);
assert.equal(C(b,[calendar[0],calendar[0]],a),null);
assert.equal(D(pinned,{campaign_id:b,id:a,platform:"youtube"}),true);
assert.equal(D(pinned,{campaign_id:c,id:a,platform:"youtube"}),false);
assert.equal(D(pinned,{campaign_id:b,id:c,platform:"youtube"}),false);
assert.equal(D(pinned,{campaign_id:b,id:a,platform:"tiktok"}),false);
console.log("10 calendar draft selection assertions passed");
