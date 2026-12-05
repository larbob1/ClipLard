// Offline source parser using the already installed TypeScript dependency.
// Does not install anything, start Vite, invoke native code or typecheck React.
import ts from "./typescript-loader.mjs";
import {readdirSync,readFileSync} from "node:fs";
import {dirname,join,resolve,relative} from "node:path";
import {fileURLToPath} from "node:url";

const root=fileURLToPath(new URL("../src/",import.meta.url));
const files=readdirSync(root).filter(name=>/\.(ts|tsx)$/.test(name)).sort();
const sources=new Map(files.map(name=>{
  const path=join(root,name);
  return [path,ts.createSourceFile(path,readFileSync(path,"utf8"),ts.ScriptTarget.ES2022,true,
    name.endsWith(".tsx")?ts.ScriptKind.TSX:ts.ScriptKind.TS)];
}));
const errors=[];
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
    if(spec.endsWith(".css"))continue;
    imports++;
    const base=resolve(dirname(path),spec);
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
  syntax_checked:true,react_typecheck_performed:false,native_build_performed:false},null,2));
if(errors.length||files.length===0)process.exitCode=1;
