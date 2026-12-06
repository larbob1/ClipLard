import {useRef,useState} from "react";
import {exportSubtitleSidecar,observeSubtitleExport} from "./backend";
import {beginSubtitleExport,settleSubtitleExport,subtitleExportRecoveryReference,beginSubtitleExportRecovery,settleSubtitleExportRecovery,acknowledgeSubtitleExport,type SubtitleExportRecovery,type SubtitleExportSession,type SubtitleExportRequest,type SubtitleSidecarResult,type SubtitleResult} from "./subtitleAuthoringContract";
export function useSubtitleExportSession(){
  const [state,setState]=useState<SubtitleExportSession>({state:"idle"}),current=useRef(state);
  const [recovery,setRecovery]=useState<SubtitleExportRecovery>({state:"idle"}),currentRecovery=useRef(recovery);
  function updateRecovery(next:SubtitleExportRecovery){currentRecovery.current=next;setRecovery(next);}
  function update(next:SubtitleExportSession){current.current=next;setState(next);}
  async function submit(request:SubtitleExportRequest,prepared:SubtitleSidecarResult,snapshot:SubtitleResult){
    const r=structuredClone(request),p=structuredClone(prepared),s=structuredClone(snapshot);
    const pending=beginSubtitleExport(current.current,r,p,s);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleSubtitleExport(current.current,pending,await exportSubtitleSidecar(r,p)));}
    catch{update(settleSubtitleExport(current.current,pending,null));}
    return true;
  }
  async function inspect(){
    const owner=current.current,reference=subtitleExportRecoveryReference(owner),checking=beginSubtitleExportRecovery(owner,currentRecovery.current);
    if(!reference||!checking)return;
    updateRecovery(checking);
    try{updateRecovery(settleSubtitleExportRecovery(current.current,currentRecovery.current,checking,await observeSubtitleExport(reference)));}
    catch{updateRecovery(settleSubtitleExportRecovery(current.current,currentRecovery.current,checking,null));}
  }
  function dismiss(ack:boolean){
    const next=acknowledgeSubtitleExport(current.current,currentRecovery.current,ack);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,dismiss};
}
export type SubtitleExportController=ReturnType<typeof useSubtitleExportSession>;
