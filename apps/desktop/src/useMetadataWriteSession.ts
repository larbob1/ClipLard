import {useRef,useState} from "react";
import type {JournalRecoveryController} from "./JournalRecoveryPanel";
import {reviewMetadataEditor,readMetadataRecovery} from "./backend";
import {beginMetadataWrite,settleMetadataWrite,beginMetadataRecovery,settleMetadataRecovery,resetMetadataWrite,type MetadataWriteSession,type MetadataRecovery,type MetadataWriteRequest,type MetadataEditorResult} from "./metadataAuthoringContract";

// App lifetime only; retain exact digests, never persist the submitted text or retry.
export function useMetadataWriteSession(journal:JournalRecoveryController){
  const [state,setState]=useState<MetadataWriteSession>({state:"idle"});
  const current=useRef(state);
  const [recovery,setRecovery]=useState<MetadataRecovery>({state:"idle"});
  const currentRecovery=useRef(recovery);
  function update(v:MetadataWriteSession){current.current=v;setState(v);}
  function updateRecovery(v:MetadataRecovery){currentRecovery.current=v;setRecovery(v);}
  async function submit(request:MetadataWriteRequest,snapshot:MetadataEditorResult){
    const r=structuredClone(request),pending=beginMetadataWrite(current.current,r,snapshot);
    if(!pending)return false;
    const claim=journal.claim("metadata");
    if(!claim)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleMetadataWrite(current.current,pending,await reviewMetadataEditor(r)));}
    catch{update(settleMetadataWrite(current.current,pending,null));}
    finally{journal.finish(claim);}
    return true;
  }
  async function inspect(){
    const owner=current.current,check=beginMetadataRecovery(owner,currentRecovery.current);
    if(!check||owner.state!=="uncertain")return;
    updateRecovery(check);
    try{updateRecovery(settleMetadataRecovery(current.current,currentRecovery.current,check,await readMetadataRecovery(owner.reference)));}
    catch{updateRecovery(settleMetadataRecovery(current.current,currentRecovery.current,check,null));}
  }
  function reset(reviewed:boolean){
    const next=resetMetadataWrite(current.current,currentRecovery.current,reviewed);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,recovery,submit,inspect,reset,writeAvailable:journal.available("metadata")};
}
export type MetadataWriteController=ReturnType<typeof useMetadataWriteSession>;
