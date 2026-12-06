import assert from "node:assert/strict";
import {loadContract} from "./contract-loader.mjs";
const {reviewSelection,validScopedReviewTarget,chooseAnalyticsCampaign,validAnalyticsChoices,validAnalyticsDates,selectLibraryReviewTarget,matchesLibraryReviewTarget,selectMetadataCandidate,matchesMetadataCandidate,selectSubtitleExport,matchesSubtitleExport}=await loadContract(new URL("../src/campaignReviewSelection.ts",import.meta.url));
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
const empty={primary:null,comparison:null};
const primary=chooseAnalyticsCampaign(empty,first,false,a,"primary");
assert.equal(primary.primary.id,a);
assert.equal(empty.primary,null);
const both=chooseAnalyticsCampaign(primary,last,false,b,"comparison");
assert.equal(both.primary.id,a);
assert.equal(both.comparison.id,b);
assert.equal(validAnalyticsChoices(both),true);
assert.equal(validAnalyticsChoices(primary),true);
assert.equal(validAnalyticsChoices(empty),false);
assert.strictEqual(chooseAnalyticsCampaign(both,first,false,a,"comparison"),both);
assert.strictEqual(chooseAnalyticsCampaign(both,last,false,b,"primary"),both);
assert.strictEqual(chooseAnalyticsCampaign(empty,first,true,a,"primary"),empty);
assert.strictEqual(chooseAnalyticsCampaign(empty,last,false,a,"primary"),empty);
assert.strictEqual(chooseAnalyticsCampaign(empty,null,false,a,"primary"),empty);
assert.equal(validAnalyticsChoices({primary:primary.primary,comparison:primary.primary}),false);
assert.equal(validAnalyticsDates(0,86400),true);
assert.equal(validAnalyticsDates(0,31*86400),true);
for(const [start,end] of [[0,0],[0,32*86400],[-86400,0],[0,1],[0,NaN],[4102358400,4102444800]]){
 assert.equal(validAnalyticsDates(start,end),false);
}
const library={view:"candidates",items:[{id:b,campaign_id:a,state:"pending"}]};
const chosen=selectLibraryReviewTarget(library,false,b);
assert.deepEqual(chosen,{kind:"candidate",campaignId:a,targetId:b});
assert.equal(matchesLibraryReviewTarget(chosen,"timeline",a,b),true);
assert.equal(matchesLibraryReviewTarget(chosen,"composition",a,b),true);
assert.equal(matchesLibraryReviewTarget(chosen,"export",a,b),false);
assert.equal(matchesLibraryReviewTarget(chosen,"timeline",b,b),false);
assert.equal(matchesLibraryReviewTarget(chosen,"timeline",a,a),false);
const exported=selectLibraryReviewTarget({...library,view:"exports"},false,b);
assert.equal(matchesLibraryReviewTarget(exported,"export",a,b),true);
assert.equal(matchesLibraryReviewTarget(exported,"timeline",a,b),false);
assert.equal(selectLibraryReviewTarget(library,true,b),null);
assert.equal(selectLibraryReviewTarget(library,false,a),null);
assert.equal(selectLibraryReviewTarget({...library,view:"sources"},false,b),null);
assert.equal(selectLibraryReviewTarget(null,false,b),null);
assert.equal(selectLibraryReviewTarget({...library,items:[{id:b,campaign_id:"bad",state:"pending"}]},false,b),null);
console.log("Campaign and library review selection assertions passed; no native UI validation.");

const approvedLibrary={view:"candidates",items:[{id:b,campaign_id:a,state:"approved"}]};
const metadataTarget=selectMetadataCandidate(approvedLibrary,false,b);
assert.deepEqual(metadataTarget,{kind:"candidate",campaignId:a,targetId:b});
assert.equal(matchesMetadataCandidate(metadataTarget,a,b),true);
assert.equal(matchesMetadataCandidate(metadataTarget,b,b),false);
assert.equal(matchesMetadataCandidate(metadataTarget,a,a),false);
assert.equal(matchesMetadataCandidate({...metadataTarget,kind:"export"},a,b),false);
for(const page of [null,library,{...approvedLibrary,view:"exports"},
  {...approvedLibrary,items:[{id:b,campaign_id:a,state:"rejected"}]},
  {...approvedLibrary,items:[{id:b,campaign_id:"bad",state:"approved"}]},
  {...approvedLibrary,items:[...approvedLibrary.items,...approvedLibrary.items]}])assert.equal(selectMetadataCandidate(page,false,b),null);
assert.equal(selectMetadataCandidate(approvedLibrary,true,b),null);
assert.equal(selectMetadataCandidate(approvedLibrary,false,a),null);
assert.equal(selectMetadataCandidate(approvedLibrary,false,b.toUpperCase()),null);
console.log("Approved candidate metadata selection assertions passed");

const finalizedLibrary={view:"exports",items:[{id:b,campaign_id:a,state:"exported"}]};
const subtitleTarget=selectSubtitleExport(finalizedLibrary,false,b);
assert.deepEqual(subtitleTarget,{kind:"export",campaignId:a,targetId:b});
assert.equal(matchesSubtitleExport(subtitleTarget,a,b),true);
assert.equal(matchesSubtitleExport(subtitleTarget,b,b),false);
assert.equal(matchesSubtitleExport(subtitleTarget,a,a),false);
assert.equal(matchesSubtitleExport({...subtitleTarget,kind:"candidate"},a,b),false);
for(const page of [null,library,{...finalizedLibrary,view:"candidates"},
  {...finalizedLibrary,items:[{id:b,campaign_id:a,state:"prepared"}]},
  {...finalizedLibrary,items:[{id:b,campaign_id:a,state:"failed"}]},
  {...finalizedLibrary,items:[{id:b,campaign_id:"bad",state:"exported"}]},
  {...finalizedLibrary,items:[...finalizedLibrary.items,...finalizedLibrary.items]}])assert.equal(selectSubtitleExport(page,false,b),null);
assert.equal(selectSubtitleExport(finalizedLibrary,true,b),null);
assert.equal(selectSubtitleExport(finalizedLibrary,false,a),null);
assert.equal(selectSubtitleExport(finalizedLibrary,false,b.toUpperCase()),null);
console.log("Finalized export subtitle selection assertions passed");
