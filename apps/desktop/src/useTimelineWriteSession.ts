import {useRef,useState} from "react";
import {reviewTimelineEdit,readTimelineRecovery} from "./backend";
import {beginTimelineWrite,settleTimelineWrite,beginTimelineRecovery,settleTimelineRecovery,dismissTimelineSession,type TimelineWriteSession,type TimelineSaveRequest,type TimelineResult,type TimelineRecoverySession} from "./timelineEditorContract";

export function useTimelineWriteSession(){
  const [state,setState]=useState<TimelineWriteSession>({state:"idle"});
  const current=useRef(state);
  const [recovery,setRecovery]=useState<TimelineRecoverySession>({state:"idle"});
  const currentRecovery=useRef(recovery);
  function update(v:TimelineWriteSession){current.current=v;setState(v);}
  function updateRecovery(v:TimelineRecoverySession){currentRecovery.current=v;setRecovery(v);}
  async function submit(request:TimelineSaveRequest,snapshot:TimelineResult){
    const r=structuredClone(request),s=structuredClone(snapshot),pending=beginTimelineWrite(current.current,r,s);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleTimelineWrite(current.current,pending,await reviewTimelineEdit(r),s));}
    catch{update(settleTimelineWrite(current.current,pending,null,s));}
    return true;
  }
  async function inspect(){
    const owner=current.current,checking=beginTimelineRecovery(owner,currentRecovery.current);
    if(!checking||owner.state!=="uncertain")return;
    updateRecovery(checking);
    try{updateRecovery(settleTimelineRecovery(current.current,currentRecovery.current,checking,await readTimelineRecovery(owner.reference)));}
    catch{updateRecovery(settleTimelineRecovery(current.current,currentRecovery.current,checking,null));}
  }
  function dismiss(ack:boolean){
    const next=dismissTimelineSession(current.current,currentRecovery.current,ack);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,dismiss};
}
export type TimelineWriteController=ReturnType<typeof useTimelineWriteSession>;
