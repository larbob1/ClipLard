import {useRef,useState} from "react";
import {reviewTimelineEdit} from "./backend";
import {beginTimelineWrite,settleTimelineWrite,dismissTimelineWrite,type TimelineWriteSession,type TimelineSaveRequest,type TimelineResult} from "./timelineEditorContract";

export function useTimelineWriteSession(){
  const [state,setState]=useState<TimelineWriteSession>({state:"idle"});
  const current=useRef(state);
  function update(v:TimelineWriteSession){current.current=v;setState(v);}
  async function submit(request:TimelineSaveRequest,snapshot:TimelineResult){
    const r=structuredClone(request),s=structuredClone(snapshot),pending=beginTimelineWrite(current.current,r,s);
    if(!pending)return false;
    update(pending);
    try{update(settleTimelineWrite(current.current,pending,await reviewTimelineEdit(r),s));}
    catch{update(settleTimelineWrite(current.current,pending,null,s));}
    return true;
  }
  function dismiss(ack:boolean){
    const next=dismissTimelineWrite(current.current,ack);
    if(next===current.current)return false;
    update(next);return true;
  }
  return {state,submit,dismiss};
}
export type TimelineWriteController=ReturnType<typeof useTimelineWriteSession>;
