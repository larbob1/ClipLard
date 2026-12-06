import {useRef,useState} from "react";
import {confirmReservation,readSlotRecovery} from "./backend";
import {beginReservationSession,settleReservationSession,resetReservationSession,slotRecoveryReference,beginSlotRecovery,settleSlotRecovery,type SlotRecoveryCheck,type ReservationSession,type ReservationSelection,type ReservationPlan} from "./reservationContract";
import type {DraftReviewIdentity} from "./draftReviewContract";

// App-lifetime guard only; no persistent journal or automatic retry.
export function useReservationSession(){
  const [state,setState]=useState<ReservationSession>({state:"idle"});
  const current=useRef<ReservationSession>(state);
  const [recovery,setRecovery]=useState<SlotRecoveryCheck>({state:"idle"});
  const recoveryCurrent=useRef<SlotRecoveryCheck>(recovery);
  function update(next:ReservationSession){current.current=next;setState(next);}
  function updateRecovery(next:SlotRecoveryCheck){recoveryCurrent.current=next;setRecovery(next);}
  async function confirm(draft:DraftReviewIdentity,selection:ReservationSelection,plan:ReservationPlan,confirmed:boolean){
    const pending=beginReservationSession(current.current,selection,draft,plan,confirmed);
    if(!pending)return false;
    updateRecovery({state:"idle"});update(pending);
    try{update(settleReservationSession(current.current,pending,await confirmReservation(draft,selection,plan,confirmed)));}
    catch{update(settleReservationSession(current.current,pending,null));}
    return true;
  }
  async function checkRecovery(){
    const owner=current.current,check=beginSlotRecovery(owner,recoveryCurrent.current);
    if(!check||owner.state!=="uncertain")return;
    updateRecovery(check);
    try{updateRecovery(settleSlotRecovery(current.current,recoveryCurrent.current,check,await readSlotRecovery(slotRecoveryReference(owner.reference))));}
    catch{updateRecovery(settleSlotRecovery(current.current,recoveryCurrent.current,check,null));}
  }
  function reset(reviewed:boolean){
    if(recoveryCurrent.current.state==="checking")return false;
    const next=resetReservationSession(current.current,recoveryCurrent.current,reviewed);
    if(next===current.current)return false;
    updateRecovery({state:"idle"});update(next);return true;
  }
  return {state,confirm,reset,recovery,checkRecovery};
}
export type ReservationController=ReturnType<typeof useReservationSession>;
