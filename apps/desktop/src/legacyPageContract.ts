// Older desktop list routes clamp an out-of-range request to the last page.
// A self-consistent response to a different page must not be displayed.
export function matchesClampedPage(requested:unknown,page:unknown,total:unknown,pageSize:unknown):boolean{
  return typeof requested==="number"&&Number.isSafeInteger(requested)&&requested>=0&&requested<=40000&&
    typeof total==="number"&&Number.isSafeInteger(total)&&total>=0&&pageSize===25&&
    page===Math.min(requested,Math.max(0,Math.floor((total-1)/25)));
}
export function densePageRows(value:unknown):value is unknown[]{
  if(!Array.isArray(value)||value.length>25)return false;
  for(let i=0;i<value.length;i++)if(!Object.hasOwn(value,i))return false;
  return true;
}
