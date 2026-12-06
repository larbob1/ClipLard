// Local package metadata inventory only. No imports from installed packages,
// subprocesses, registry requests, dependency resolution, or file writes.
import {lstatSync,readFileSync,realpathSync} from "node:fs";
import {join,relative,isAbsolute,sep} from "node:path";
import {fileURLToPath} from "node:url";

const root=fileURLToPath(new URL("../",import.meta.url));
const names=["@tauri-apps/api","@tauri-apps/cli","@types/react","@types/react-dom",
  "react","react-dom","typescript","vite"];
const inside=(base,path)=>{
  const rel=relative(base,path);
  return rel!==""&&rel!==".."&&!rel.startsWith(".."+sep)&&!isAbsolute(rel);
};
function readMetadata(path){
  const info=lstatSync(path);
  if(!info.isFile()||info.size>262144)throw Error("Unsupported package metadata");
  return JSON.parse(readFileSync(path,"utf8"));
}
function lockState(path){
  try{
    const info=lstatSync(path);
    return info.isFile()&&info.size>0?"present":"unsupported";
  }catch(e){return e?.code==="ENOENT"?"missing":"unknown";}
}
const manifest=readMetadata(join(root,"package.json"));
const declared={...manifest.dependencies,...manifest.devDependencies};
if(Object.keys(declared).sort().join("|")!==names.join("|"))throw Error("Review changed dependency inventory");
const versionPattern=/^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/;
const packages=names.map(name=>{
  const requested=declared[name];
  if(typeof requested!=="string"||!/^[~^]?[0-9]+\.[0-9]+\.[0-9]+$/.test(requested))throw Error("Review changed dependency range");
  let state="missing",version=null;
  try{
    const modules=join(root,"node_modules");
    const path=join(modules,name,"package.json");
    const actual=realpathSync(path);
    if(!inside(realpathSync(root),actual)||!inside(modules,actual))throw Error("Unsupported package location");
    const data=readMetadata(path);
    if(data.name!==name||typeof data.version!=="string"||data.version.length>100||!versionPattern.test(data.version))throw Error("Unsupported package identity");
    state="metadata_detected";version=data.version;
  }catch(e){if(e?.code!=="ENOENT")state="unknown";}
  return {name,requested,state,version};
});
const locks={npm:lockState(join(root,"package-lock.json")),cargo:lockState(join(root,"src-tauri","Cargo.lock"))};
console.log(JSON.stringify({schema_version:1,node_version:process.versions.node,packages,locks,
  all_package_metadata_detected:packages.every(p=>p.state==="metadata_detected"),
  lockfiles_present:Object.values(locks).every(v=>v==="present"),
  version_compatibility_verified:false,dependency_integrity_verified:false,dependency_resolution_performed:false,
  native_dependencies_verified:false,installation_performed:false,network_access_performed:false,
  native_build_performed:false},null,2));
