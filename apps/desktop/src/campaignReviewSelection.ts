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

export type AnalyticsCampaignChoice={id:string;name:string};
export type AnalyticsChoices={primary:AnalyticsCampaignChoice|null;comparison:AnalyticsCampaignChoice|null};
// Copy only the two explicitly selected records. Page browsing never selects automatically.
export function chooseAnalyticsCampaign(choices:AnalyticsChoices,status:CampaignReviewPage|null,loading:boolean,
  id:string,role:keyof AnalyticsChoices):AnalyticsChoices{
  if(!/^[0-9a-f]{32}$/.test(id)||reviewSelection(status,loading,id).selected!==id)return choices;
  const found=status?.campaigns.find(c=>c.id===id);
  if(!found)return choices;
  const other=role==="primary"?choices.comparison:choices.primary;
  if(other?.id===id)return choices;
  return {...choices,[role]:{id:found.id,name:found.name}};
}
export function validAnalyticsChoices(choices:AnalyticsChoices):boolean{
  return choices.primary!==null&&/^[0-9a-f]{32}$/.test(choices.primary.id)&&
    (choices.comparison===null||(/^[0-9a-f]{32}$/.test(choices.comparison.id)&&choices.comparison.id!==choices.primary.id));
}
export function validAnalyticsDates(start:number,end:number):boolean{
  return Number.isSafeInteger(start)&&Number.isSafeInteger(end)&&start>=0&&end<=4102358400&&
    start%86400===0&&end%86400===0&&end>start&&end-start<=31*86400;
}

export type LibraryReviewTarget={kind:"candidate"|"export";campaignId:string;targetId:string};
type LibraryReviewPage={view:string;items:readonly {id:string;campaign_id:string;state:string}[]};
// Select an exact record from the current validated library page, not a campaign-list page.
export function selectLibraryReviewTarget(page:LibraryReviewPage|null,loading:boolean,id:string):LibraryReviewTarget|null{
  if(loading||!page||(page.view!=="candidates"&&page.view!=="exports")||!/^[0-9a-f]{32}$/.test(id))return null;
  const row=page.items.find(item=>item.id===id);
  if(!row||!/^[0-9a-f]{32}$/.test(row.campaign_id))return null;
  return {kind:page.view==="candidates"?"candidate":"export",campaignId:row.campaign_id,targetId:row.id};
}
export function matchesLibraryReviewTarget(target:LibraryReviewTarget,mode:string,campaign:string,id:string):boolean{
  return (target.kind==="candidate"&&(mode==="timeline"||mode==="composition")||target.kind==="export"&&mode==="export")
    &&/^[0-9a-f]{32}$/.test(campaign)&&/^[0-9a-f]{32}$/.test(id)
    &&target.campaignId===campaign&&target.targetId===id;
}

export type MetadataCandidateTarget={kind:"candidate";campaignId:string;targetId:string};
// Only explicitly selected approved rows from a validated candidate page.
export function selectMetadataCandidate(page:LibraryReviewPage|null,loading:boolean,id:string):MetadataCandidateTarget|null{
  if(loading||!page||page.view!=="candidates"||!/^[0-9a-f]{32}$/.test(id))return null;
  const rows=page.items.filter(item=>item.id===id);
  if(rows.length!==1||rows[0].state!=="approved"||!/^[0-9a-f]{32}$/.test(rows[0].campaign_id))return null;
  return {kind:"candidate",campaignId:rows[0].campaign_id,targetId:id};
}
export function matchesMetadataCandidate(target:MetadataCandidateTarget,campaign:string,id:string):boolean{
  return target.kind==="candidate"&&/^[0-9a-f]{32}$/.test(campaign)&&/^[0-9a-f]{32}$/.test(id)&&
    campaign===target.campaignId&&id===target.targetId;
}

export type SubtitleExportTarget={kind:"export";campaignId:string;targetId:string};
// Recorded finalized export selection is not an integrity or eligibility grant.
export function selectSubtitleExport(page:LibraryReviewPage|null,loading:boolean,id:string):SubtitleExportTarget|null{
  if(loading||!page||page.view!=="exports"||!/^[0-9a-f]{32}$/.test(id))return null;
  const rows=page.items.filter(item=>item.id===id);
  if(rows.length!==1||rows[0].state!=="exported"||!/^[0-9a-f]{32}$/.test(rows[0].campaign_id))return null;
  return {kind:"export",campaignId:rows[0].campaign_id,targetId:id};
}
export function matchesSubtitleExport(target:SubtitleExportTarget,campaign:string,id:string):boolean{
  return target.kind==="export"&&/^[0-9a-f]{32}$/.test(campaign)&&/^[0-9a-f]{32}$/.test(id)&&
    campaign===target.campaignId&&id===target.targetId;
}
