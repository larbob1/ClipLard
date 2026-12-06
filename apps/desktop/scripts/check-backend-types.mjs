// Strict source-only check of backend.ts and its local dependencies.
// The virtual IPC declaration is a diagnostic aid, NOT the installed Tauri API.
import ts from "./typescript-loader.mjs";
import {existsSync} from "node:fs";
import {join,relative} from "node:path";
import {fileURLToPath} from "node:url";

const root=fileURLToPath(new URL("../src/",import.meta.url));
const entry=join(root,"backend.ts");
const shim=join(root,"__offline_tauri_core__.d.ts");
if(!existsSync(entry)||existsSync(shim))throw new Error("Invalid backend check source layout");
const declaration="export declare function invoke<T>(cmd:string,args?:Record<string,unknown>):Promise<T>;\n";
const options={target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext,
  moduleResolution:ts.ModuleResolutionKind.Bundler,lib:["lib.es2022.d.ts","lib.dom.d.ts","lib.dom.iterable.d.ts"],
  strict:true,noEmit:true,skipLibCheck:true,isolatedModules:true,types:[]};
const host=ts.createCompilerHost(options);
const getSourceFile=host.getSourceFile.bind(host);
const canonical=path=>host.getCanonicalFileName(path.replaceAll("\\","/"));
const isShim=path=>canonical(path)===canonical(shim);
host.getSourceFile=(path,...args)=>isShim(path)?ts.createSourceFile(path,declaration,options.target,true):getSourceFile(path,...args);
// Only this single external contract is substituted. Any other external
// import remains unresolved rather than being silently typed as any.
host.resolveModuleNames=(names,containingFile)=>names.map(name=>{
  if(name==="@tauri-apps/api/core")return {resolvedFileName:shim,extension:ts.Extension.Dts,isExternalLibraryImport:true};
  if(!name.startsWith("."))return undefined;
  return ts.resolveModuleName(name,containingFile,options,host).resolvedModule;
});
const program=ts.createProgram([entry,shim],options,host);
const diagnostics=ts.getPreEmitDiagnostics(program);
const errors=diagnostics.map(d=>{
  const location=d.file?d.file.getLineAndCharacterOfPosition(d.start??0):null;
  return {file:d.file?relative(root,d.file.fileName).replaceAll("\\","/"):null,
    line:location?location.line+1:null,column:location?location.character+1:null,
    code:d.code,message:ts.flattenDiagnosticMessageText(d.messageText,"\n")};
});
const sourceFiles=program.getSourceFiles().filter(f=>!f.isDeclarationFile).map(f=>relative(root,f.fileName).replaceAll("\\","/")).sort();
console.log(JSON.stringify({compiler_version:ts.version,source_files:sourceFiles,errors,
  strict_backend_typecheck_performed:true,virtual_ipc_declaration:true,
  real_tauri_types_checked:false,react_typecheck_performed:false,native_build_performed:false},null,2));
if(errors.length)process.exitCode=1;
