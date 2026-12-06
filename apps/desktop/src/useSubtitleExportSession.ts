import {useRef,useState} from "react";
import {exportSubtitleSidecar} from "./backend";
import {beginSubtitleExport,settleSubtitleExport,dismissSubtitleExport,type SubtitleExportSession,type SubtitleExportRequest,type SubtitleSidecarResult,type SubtitleResult} from "./subtitleAuthoringContract";
export function useSubtitleExportSession(){
  const [state,setState]=useState<SubtitleExportSession>({state:"idle"}),current=useRef(state);
  function update(next:SubtitleExportSession){current.current=next;setState(next);}
  async function submit(request:SubtitleExportRequest,prepared:SubtitleSidecarResult,snapshot:SubtitleResult){
    const r=structuredClone(request),p=structuredClone(prepared),s=structuredClone(snapshot);
    const pending=beginSubtitleExport(current.current,r,p,s);
    if(!pending)return false;
    update(pending);
    try{update(settleSubtitleExport(current.current,pending,await exportSubtitleSidecar(r,p)));}
    catch{update(settleSubtitleExport(current.current,pending,null));}
    return true;
  }
  function dismiss(ack:boolean){
    const next=dismissSubtitleExport(current.current,ack);
    if(next===current.current)return false;
    update(next);return true;
  }
  return {state,submit,dismiss};
}
export type SubtitleExportController=ReturnType<typeof useSubtitleExportSession>;
