import {useRef,useState} from "react";
import {createMockDraft,readDraftRecovery} from "./backend";
import {beginDraftSession,settleDraftSession,resetDraftSession,recoveryReference,beginDraftRecovery,settleDraftRecovery,type DraftRecoveryCheck,type DraftCreationSession,type DraftSelection,type DraftPlan} from "./draftCreateContract";

// App-lifetime only. Never persist metadata or imply a restart-safe journal.
export function useDraftCreationSession(){
  const [state,setState]=useState<DraftCreationSession>({state:"idle"});
  const current=useRef<DraftCreationSession>(state);
  const [recovery,setRecovery]=useState<DraftRecoveryCheck>({state:"idle"});
  const recoveryCurrent=useRef<DraftRecoveryCheck>(recovery);
  function update(next:DraftCreationSession){current.current=next;setState(next);}
  function updateRecovery(next:DraftRecoveryCheck){recoveryCurrent.current=next;setRecovery(next);}
  async function create(selection:DraftSelection,plan:DraftPlan,confirmed:boolean){
    const pending=beginDraftSession(current.current,selection,plan,confirmed);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{
      const receipt=await createMockDraft(selection,plan,confirmed);
      update(settleDraftSession(current.current,pending,receipt));
    }catch{
      update(settleDraftSession(current.current,pending,null));
    }
    return true;
  }
  async function checkRecovery(){
    const owner=current.current;
    const check=beginDraftRecovery(owner,recoveryCurrent.current);
    if(!check||owner.state!=="uncertain")return;
    updateRecovery(check);
    try{
      const result=await readDraftRecovery(recoveryReference(owner.reference));
      updateRecovery(settleDraftRecovery(current.current,recoveryCurrent.current,check,result));
    }catch{
      updateRecovery(settleDraftRecovery(current.current,recoveryCurrent.current,check,null));
    }
  }
  function reset(reviewed:boolean){
    if(recoveryCurrent.current.state==="checking")return false;
    const next=resetDraftSession(current.current,recoveryCurrent.current,reviewed);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,create,reset,recovery,checkRecovery};
}
export type DraftCreationController=ReturnType<typeof useDraftCreationSession>;
