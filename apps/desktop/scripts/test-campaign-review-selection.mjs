import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {reviewSelection,validScopedReviewTarget}=await loadContract(new URL("../src/campaignReviewSelection.ts",import.meta.url));
const a="a".repeat(32),b="b".repeat(32);
const first={page:0,page_size:25,campaign_count:26,campaigns:[{id:a,name:"Same name"}]};
const last={page:1,page_size:25,campaign_count:26,campaigns:[{id:b,name:"Same name"}]};
assert.deepEqual(reviewSelection(first,false,a),{selected:a,previous:false,next:true});
assert.deepEqual(reviewSelection(last,false,b),{selected:b,previous:true,next:false});
assert.equal(reviewSelection(last,false,a).selected,"");
assert.equal(reviewSelection(first,false,"").selected,"");
for(const [status,loading] of [[null,false],[first,true],[{...first,campaign_count:0,campaigns:[]},false]]){
 assert.deepEqual(reviewSelection(status,loading,a),{selected:"",previous:false,next:false});
}
assert.equal(reviewSelection({...first,page:40000,campaign_count:1000100},false,a).next,false);
assert.equal(validScopedReviewTarget(first,false,a,b),true);
assert.equal(validScopedReviewTarget(last,false,a,b),false);
assert.equal(validScopedReviewTarget(first,true,a,b),false);
assert.equal(validScopedReviewTarget(null,false,a,b),false);
assert.equal(validScopedReviewTarget(first,false,"",b),false);
assert.equal(validScopedReviewTarget(first,false,a,""),false);
assert.equal(validScopedReviewTarget(first,false,a,b.toUpperCase()),false);
assert.equal(validScopedReviewTarget(first,false,a,b+"0"),false);
console.log("Campaign review selection assertions passed; no native UI validation.");
