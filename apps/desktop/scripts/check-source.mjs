// Offline source parser using the already installed TypeScript dependency.
// Does not install anything, start Vite, invoke native code or typecheck React.
import ts from "./typescript-loader.mjs";
import {readdirSync,readFileSync,lstatSync} from "node:fs";
import {dirname,join,resolve,relative} from "node:path";
import {fileURLToPath} from "node:url";

const root=fileURLToPath(new URL("../src/",import.meta.url));
const errors=[];
const assets=new Set();
function inventory(dir){
  const files=[];
  for(const entry of readdirSync(dir,{withFileTypes:true})){
    const path=join(dir,entry.name);
    if(entry.isSymbolicLink())errors.push(relative(root,path)+": symbolic link not reviewed");
    else if(entry.isDirectory())files.push(...inventory(path));
    else if(entry.isFile()){
      if(/\.(ts|tsx)$/.test(entry.name))files.push(relative(root,path));
      else if(entry.name.endsWith(".css"))assets.add(path);
    }
  }
  return files;
}
if(lstatSync(root.replace(/[\\/]$/,"" )).isSymbolicLink())throw new Error("Source root must not be a symbolic link");
const files=inventory(root).sort();
const sources=new Map(files.map(name=>{
  const path=join(root,name);
  return [path,ts.createSourceFile(path,readFileSync(path,"utf8"),ts.ScriptTarget.ES2022,true,
    name.endsWith(".tsx")?ts.ScriptKind.TSX:ts.ScriptKind.TS)];
}));
const exportsOf=source=>{
  const names=new Set();
  for(const node of source.statements){
    const modifiers=ts.canHaveModifiers(node)?ts.getModifiers(node):undefined;
    if(modifiers?.some(m=>m.kind===ts.SyntaxKind.ExportKeyword)){
      if(modifiers.some(m=>m.kind===ts.SyntaxKind.DefaultKeyword))names.add("default");
      else if(ts.isVariableStatement(node)){
        for(const decl of node.declarationList.declarations)if(ts.isIdentifier(decl.name))names.add(decl.name.text);
      }else if(node.name&&ts.isIdentifier(node.name))names.add(node.name.text);
    }
    if(ts.isExportDeclaration(node)&&!node.moduleSpecifier&&node.exportClause&&ts.isNamedExports(node.exportClause)){
      for(const element of node.exportClause.elements)names.add(element.name.text);
    }
  }
  return names;
};
// Binding diagnostics catch duplicate declarations that a syntax parser misses.
// Restrict the compiler host to inventoried local sources and do not resolve
// imports or ambient libraries. This is NOT a complete semantic typecheck.
const options={target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.ESNext,
  jsx:ts.JsxEmit.ReactJSX,noResolve:true,noLib:true,types:[],strict:true};
const host=ts.createCompilerHost(options);
host.getSourceFile=path=>sources.get(path);
host.fileExists=path=>sources.has(path);
host.readFile=path=>sources.get(path)?.text;
const program=ts.createProgram([...sources.keys()],options,host);
const declarationCodes=new Set([2300,2393,2395,2451]);
for(const [path,source] of sources){
  for(const diagnostic of program.getSemanticDiagnostics(source)){
    if(!declarationCodes.has(diagnostic.code))continue;
    const line=source.getLineAndCharacterOfPosition(diagnostic.start??0).line+1;
    errors.push(relative(root,path)+":"+line+": declaration TS"+diagnostic.code);
  }
}
let imports=0;
for(const [path,source] of sources){
  const name=relative(root,path);
  for(const diagnostic of source.parseDiagnostics??[]){
    const line=source.getLineAndCharacterOfPosition(diagnostic.start??0).line+1;
    errors.push(name+":"+line+": syntax TS"+diagnostic.code);
  }
  for(const node of source.statements){
    if(!ts.isImportDeclaration(node)||!ts.isStringLiteral(node.moduleSpecifier))continue;
    const spec=node.moduleSpecifier.text;
    if(!spec.startsWith("."))continue;
    imports++;
    const base=resolve(dirname(path),spec);
    if(spec.endsWith(".css")){
      if(!assets.has(base))errors.push(name+": unresolved local stylesheet "+spec);
      continue;
    }
    const target=[base,base+".ts",base+".tsx",join(base,"index.ts"),join(base,"index.tsx")].find(p=>sources.has(p));
    if(!target){errors.push(name+": unresolved local module "+spec);continue;}
    const available=exportsOf(sources.get(target));
    const clause=node.importClause;
    if(clause?.name&&!available.has("default"))errors.push(name+": missing default export from "+spec);
    if(clause?.namedBindings&&ts.isNamedImports(clause.namedBindings)){
      for(const element of clause.namedBindings.elements){
        const imported=(element.propertyName??element.name).text;
        if(!available.has(imported))errors.push(name+": missing local export "+imported+" from "+spec);
      }
    }
  }
}
console.log(JSON.stringify({compiler_version:ts.version,source_files:files.length,local_imports:imports,errors,
  syntax_checked:true,declaration_conflicts_checked:true,react_typecheck_performed:false,native_build_performed:false},null,2));
if(errors.length||files.length===0)process.exitCode=1;
