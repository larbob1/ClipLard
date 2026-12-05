// Development tools only. Use an explicitly selected installed compiler or the local dependency.
import {createRequire} from "node:module";
import {isAbsolute} from "node:path";
const require=createRequire(import.meta.url);
const selected=process.env.CLIPLARD_TYPESCRIPT_MODULE;
if(selected!==undefined&&!isAbsolute(selected))throw new Error("Expected absolute TypeScript module path");
const ts=require(selected??"typescript");
if(typeof ts.version!=="string"||typeof ts.createSourceFile!=="function")throw new Error("Invalid TypeScript compiler module");
export default ts;
