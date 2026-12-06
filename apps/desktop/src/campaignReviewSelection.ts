// Selection is scoped to the current validated status page, never a readiness grant.
export type CampaignReviewPage={page:number;page_size:25;campaign_count:number;campaigns:readonly {id:string;name:string}[]};
export function reviewSelection(status:CampaignReviewPage|null,loading:boolean,id:string){
  const available=!loading&&status!==null;
  const selected=available&&status.campaigns.some(c=>c.id===id)?id:"";
  return {selected,previous:available&&status.page>0,
    next:available&&status.page<40000&&(status.page+1)*status.page_size<status.campaign_count};
}

// Explicit campaign and target identifiers are both required for a scoped review.
export function validScopedReviewTarget(status:CampaignReviewPage|null,loading:boolean,campaign:string,target:string):boolean{
  return /^[0-9a-f]{32}$/.test(campaign)&&reviewSelection(status,loading,campaign).selected===campaign
    &&/^[0-9a-f]{32}$/.test(target);
}
