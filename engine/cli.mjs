import {readFileSync,writeFileSync,renameSync,mkdirSync,rmdirSync,existsSync} from "node:fs";
import {randomUUID} from "node:crypto";
import {resolve,dirname} from "node:path";
import {audit,gate,enqueue,run} from "./core.mjs";
const read=p=>JSON.parse(readFileSync(p,"utf8"));
const out=x=>console.log(JSON.stringify(x,null,2));
const [cmd,...args]=process.argv.slice(2);
function transaction(file,fn){
  file=resolve(file);mkdirSync(dirname(file),{recursive:true});
  const lock=file+".lock";mkdirSync(lock);
  try{
    const state=existsSync(file)?read(file):{version:1,jobs:[]};
    if(state.version!==1||!Array.isArray(state.jobs))throw Error("Invalid state");
    const result=fn(state);
    const tmp=file+"."+randomUUID()+".tmp";
    writeFileSync(tmp,JSON.stringify(state,null,2),{mode:0o600,flag:"wx"});
    renameSync(tmp,file);
    return result;
  }finally{rmdirSync(lock);}
}
try{
  if(cmd==="audit"&&args.length===1)out(audit(read(args[0])));
  else if(cmd==="compare"&&args.length===2){const result=gate(read(args[0]),read(args[1]));out(result);if(!result.pass)process.exitCode=2;}
  else if(cmd==="enqueue"&&args.length===2)out({queued:transaction(args[0],s=>enqueue(s,read(args[1])))});
  else if(cmd==="run"&&args.length===1){const result=transaction(args[0],s=>run(s,new Date().toISOString()));out(result);if(result?.status==="failed")process.exitCode=1;}
  else if(cmd==="status"&&args.length===1)out(read(args[0]));
  else throw Error("Usage: audit OBSERVATIONS | compare BEFORE AFTER | enqueue STATE JOB | run STATE | status STATE");
}catch(e){console.error(JSON.stringify({error:e.message}));process.exitCode=1;}
