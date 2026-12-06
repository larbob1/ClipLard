import {useRef,useState} from "react";
import {CampaignReviewSelector,type CampaignReviewSource} from "./CampaignReviewSelector";
import {reviewSelection} from "./campaignReviewSelection";
import {readBrandingInventory} from "./backend";
import {BrandingEditorPanel,type BrandingSelection} from "./BrandingEditorPanel";
import type {BrandingWriteController} from "./useBrandingWriteSession";
import {validBrandingInventoryRequest,visibleBrandingInventory,brandingPageNavigation,type BrandingInventory,type BrandingInventoryRequest,type BrandingItem} from "./brandingInventoryContract";

const stamp=(s:number)=>new Date(s*1000).toISOString();
export function BrandingInventoryPanel({source,controller,onWriteStart}:{source:CampaignReviewSource;controller:BrandingWriteController;onWriteStart:()=>void}){
  const [campaign,setCampaign]=useState(""),[page,setPage]=useState(0),[inventory,setInventory]=useState<BrandingInventory|null>(null);
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const lock=useRef(false);
  const [editor,setEditor]=useState<BrandingSelection|null>(null);
  const [editorError,setEditorError]=useState("");
  const available=campaign!==""&&reviewSelection(source.status,source.loading,campaign).selected===campaign;
  const blocked=busy||source.loading||editor!==null||controller.state.state!=="idle";
  const request:BrandingInventoryRequest={campaign_id:campaign,page};
  const selected=visibleBrandingInventory(inventory,request,available&&!busy);
  const nav=brandingPageNavigation(selected);
  function changeScope(id:string){setCampaign(id);setPage(0);setInventory(null);setError("");setEditor(null);setEditorError("");}
  function openEditor(item:BrandingItem|null){
    if(lock.current||blocked||!available||!selected)return;
    if(item&&(item.logo!==null||item.revision>=10000||!selected.items.includes(item)))return;
    try{
      // Generate one stable identity before preparation, never at submission.
      const tid=item?.template_id??Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
      setEditor({campaign_id:campaign,template_id:tid,head:item?structuredClone(item):null,observed_at:selected.observed_at});setEditorError("");
    }catch{setEditorError("Secure template identity generation unavailable.");}
  }
  async function load(nextPage:number){
    const r={campaign_id:campaign,page:nextPage};
    if(lock.current||blocked||!available||!validBrandingInventoryRequest(r))return;
    lock.current=true;setBusy(true);setInventory(null);setError("");setPage(nextPage);
    try{setInventory(await readBrandingInventory(r));}
    catch{setError("Branding inventory unavailable. Check the selected campaign and recorded template integrity.");}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="panel" aria-label="Recorded branding templates">
    <h2>Branding templates</h2>
    <p>Browse the latest recorded template revision for each template in a campaign. This verifies stored metadata, not current logo files, fonts, layout or rendering compatibility.</p>
    <form className="campaign-editor" aria-busy={busy} onSubmit={e=>{e.preventDefault();void load(0);}}>
      <CampaignReviewSelector source={source} value={campaign} busy={blocked} onChange={changeScope}/>
      <button type="submit" disabled={blocked||!available}>{busy?"Loading branding records…":"Load or refresh branding templates"}</button>
    </form>
    <p role="status">{busy?"Reading recorded branding templates…":error||(selected?selected.total.toLocaleString()+" recorded template heads.":"Select a campaign and load its branding records.")}</p>
    {selected&&<div className="campaign">
      <button type="button" disabled={blocked} onClick={()=>openEditor(null)}>Create logo-free template</button>
      <p role="status">{editorError}</p>
      <p>Observed {stamp(selected.observed_at)} · Page {selected.page+1} of {Math.max(1,Math.min(selected.page_limit+1,Math.ceil(selected.total/selected.page_size)))}</p>
      {selected.browsing_limited&&<p>Only the bounded first 1,000,025 template heads are available in this browser.</p>}
      <p>Each page is a separate recorded snapshot. Refresh to inspect changes.</p>
      {selected.items.length?<div className="table-wrap" role="region" aria-label="Branding template inventory" tabIndex={0}><table>
        <caption>Recorded branding template heads, ordered by template identity</caption>
        <thead><tr><th scope="col">Name and ID</th><th scope="col">Revision</th><th scope="col">Font</th><th scope="col">Color</th><th scope="col">Caption style</th><th scope="col">Recorded logo</th><th scope="col">Created UTC</th><th scope="col">Edit</th></tr></thead>
        <tbody>{selected.items.map(item=><tr key={item.template_id}><th scope="row">{item.name}<div><code>{item.template_id}</code></div></th>
          <td>{item.revision}<div><code>{item.sha256}</code></div></td><td>{item.font}</td><td><span aria-hidden="true" style={{display:"inline-block",backgroundColor:item.color,width:16,height:16,border:"1px solid currentColor",verticalAlign:"middle",marginRight:6}}/><code>{item.color}</code></td>
          <td>{item.caption_style}</td><td>{item.logo?<>{item.logo.width} × {item.logo.height} px (recorded)<div><code>{item.logo.sha256}</code></div></>:"None recorded"}</td><td>{stamp(item.created_at)}</td><td>{item.logo?"Asset review required":item.revision>=10000?"Revision limit":<button type="button" disabled={blocked} onClick={()=>openEditor(item)}>Edit {item.name}</button>}</td></tr>)}</tbody>
      </table></div>:<p>No recorded templates for this campaign.</p>}
      <div className="toolbar" role="group" aria-label="Branding inventory pagination">
        <button type="button" disabled={blocked||!nav.previous} onClick={()=>void load(selected.page-1)}>Previous templates</button>
        <button type="button" disabled={blocked||!nav.next} onClick={()=>void load(selected.page+1)}>Next templates</button>
        <button type="button" disabled={blocked} onClick={()=>void load(selected.page)}>Refresh current page</button>
      </div>
    </div>}
    {editor&&<BrandingEditorPanel key={editor.template_id} selection={editor} available={available&&editor.campaign_id===campaign&&!!selected} controller={controller} onClose={()=>{setEditor(null);setInventory(null);}} onWriteStart={onWriteStart}/>}
    <p>Logo paths and bytes are not returned. Logo-bearing templates remain read-only. No asset selection, media rendering or publishing occurs.</p>
  </section>;
}
