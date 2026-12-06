import {useRef,useState} from "react";
import {reviewMetadataImport} from "./backend";
import {beginImportWrite,settleImportWrite,dismissVerifiedImport,type ImportWriteSession,type ImportApplyRequest,type ImportPreviewSnapshot} from "./metadataImportContract";

// App lifetime only. The retained reference contains no path, file contents or descriptions.
export function useMetadataImportSession(){
  const [state,setState]=useState<ImportWriteSession>({state:"idle"});
  const current=useRef(state);
  function update(next:ImportWriteSession){current.current=next;setState(next);}
  async function submit(request:ImportApplyRequest,snapshot:ImportPreviewSnapshot){
    const r=structuredClone(request),s=structuredClone(snapshot),pending=beginImportWrite(current.current,r,s);
    if(!pending)return false;
    update(pending);
    try{update(settleImportWrite(current.current,pending,await reviewMetadataImport(r),s));}
    catch{update(settleImportWrite(current.current,pending,null,s));}
    return true;
  }
  function dismiss(acknowledged:boolean){
    const next=dismissVerifiedImport(current.current,acknowledged);
    if(next===current.current)return false;
    update(next);return true;
  }
  return {state,submit,dismiss};
}
export type MetadataImportController=ReturnType<typeof useMetadataImportSession>;
