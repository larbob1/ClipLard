import {useRef,useState} from "react";
import {reviewMetadataImport,readMetadataImportRecovery} from "./backend";
import {beginImportWrite,settleImportWrite,beginImportRecovery,settleImportRecovery,dismissImportSession,type ImportWriteSession,type ImportApplyRequest,type ImportPreviewSnapshot,type ImportRecoverySession,type ImportRecoveryResult} from "./metadataImportContract";

// App lifetime only. The retained reference contains no path, file contents or descriptions.
export function useMetadataImportSession(){
  const [state,setState]=useState<ImportWriteSession>({state:"idle"});
  const current=useRef(state);
  const [recovery,setRecovery]=useState<ImportRecoverySession>({state:"idle"});
  const currentRecovery=useRef(recovery);
  function update(next:ImportWriteSession){current.current=next;setState(next);}
  function updateRecovery(next:ImportRecoverySession){currentRecovery.current=next;setRecovery(next);}
  async function submit(request:ImportApplyRequest,snapshot:ImportPreviewSnapshot){
    const r=structuredClone(request),s=structuredClone(snapshot),pending=beginImportWrite(current.current,r,s);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleImportWrite(current.current,pending,await reviewMetadataImport(r),s));}
    catch{update(settleImportWrite(current.current,pending,null,s));}
    return true;
  }
  async function inspect(){
    const owner=current.current,check=beginImportRecovery(owner,currentRecovery.current);
    if(!check||check.state!=="checking")return;
    updateRecovery(check);
    const results:ImportRecoveryResult[]=[];
    try{
      for(const batch of check.batches){
        if(current.current!==owner||currentRecovery.current!==check)return;
        results.push(await readMetadataImportRecovery(batch));
      }
      updateRecovery(settleImportRecovery(current.current,currentRecovery.current,check,results));
    }catch{updateRecovery(settleImportRecovery(current.current,currentRecovery.current,check,null));}
  }
  function dismiss(acknowledged:boolean){
    const next=dismissImportSession(current.current,currentRecovery.current,acknowledged);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,dismiss};
}
export type MetadataImportController=ReturnType<typeof useMetadataImportSession>;
