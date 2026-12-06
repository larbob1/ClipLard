// Pure geometry for advisory intervals; units are SVG viewBox units, not pixels.
export const TIMELINE_WIDTH=1000;
export interface TimelineInterval {start_ms:number;end_ms:number}
export interface TimelineSpan {rank:number;x:number;width:number;start_ms:number;end_ms:number}
export function highlightTimeline(totalMs:number,intervals:readonly TimelineInterval[]):TimelineSpan[]{
  if(!Number.isSafeInteger(totalMs)||totalMs<1||totalMs>7200000||!Array.isArray(intervals)||intervals.length>50)
    throw Error("Invalid highlight timeline");
  const spans:TimelineSpan[]=[];
  for(const [index,item] of intervals.entries()){
    if(!item||!Number.isSafeInteger(item.start_ms)||!Number.isSafeInteger(item.end_ms)||
      item.start_ms<0||item.end_ms<=item.start_ms||item.end_ms>totalMs||
      spans.some(p=>item.start_ms<p.end_ms&&item.end_ms>p.start_ms))throw Error("Invalid highlight interval");
    const x=TIMELINE_WIDTH*item.start_ms/totalMs;
    const end=TIMELINE_WIDTH*item.end_ms/totalMs;
    spans.push({rank:index+1,x,width:end-x,start_ms:item.start_ms,end_ms:item.end_ms});
  }
  return spans;
}
export function formatTimelineTime(ms:number):string{
  if(!Number.isSafeInteger(ms)||ms<0||ms>7200000)throw Error("Invalid timeline timestamp");
  const hours=Math.floor(ms/3600000),minutes=Math.floor(ms/60000)%60,seconds=Math.floor(ms/1000)%60;
  return String(hours).padStart(2,"0")+":"+String(minutes).padStart(2,"0")+":"+String(seconds).padStart(2,"0")+"."+String(ms%1000).padStart(3,"0");
}
