import {createHash} from "node:crypto";
export const hash = value => createHash("sha256").update(JSON.stringify(value)).digest("hex");
export function url(value,base){
  if(typeof value!=="string" || !value.trim()) throw Error("Invalid URL");
  const u=new URL(value,base);
  if(!["http:","https:"].includes(u.protocol)||u.username||u.password||u.hash) throw Error("Invalid URL");
  return u.href;
}
export function audit(pages){
  if(!Array.isArray(pages)||!pages.length||pages.length>100000) throw Error("Expected 1–100000 observations");
  const map=new Map(), findings=[];
  const emit=(url,code,severity,detail)=>findings.push({url,code,severity,detail});
  for(const p of pages){
    const u=url(p.url);
    if(map.has(u)) throw Error("Duplicate URL: "+u);
    if(!Number.isInteger(p.status)||p.status<100||p.status>599) throw Error("Invalid status");
    for(const k of ["indexable","robotsAllowed"]) if(p[k]!==undefined&&typeof p[k]!=="boolean") throw Error("Invalid "+k);
    if(p.title!==undefined&&typeof p.title!=="string") throw Error("Invalid title");
    if(p.canonical!==undefined&&p.canonical!==null&&typeof p.canonical!=="string") throw Error("Invalid canonical");
    if(p.hreflang!==undefined&&(!p.hreflang||typeof p.hreflang!=="object"||Array.isArray(p.hreflang))) throw Error("Invalid hreflang");
    map.set(u,p);
  }
  for(const [u,p] of map){
    if(p.status!==200){emit(u,"HTTP_STATUS","high",String(p.status));continue;}
    if(p.robotsAllowed===false) emit(u,"ROBOTS_BLOCKED","high","Observed exclusion");
    if(p.indexable===false) emit(u,"NOINDEX","high","Observed noindex");
    if(p.title!==undefined&&!p.title.trim()) emit(u,"EMPTY_TITLE","medium","Observed empty title");
    if(p.canonical===null) emit(u,"CANONICAL_MISSING","medium","Observed no canonical");
    if(typeof p.canonical==="string"){
      let c;
      try{c=url(p.canonical,u);}catch{emit(u,"CANONICAL_INVALID","high",p.canonical);}
      if(c&&!map.has(c)) emit(u,"CANONICAL_UNVERIFIED","unknown",c);
      else if(c&&(map.get(c).status!==200||map.get(c).indexable===false)) emit(u,"CANONICAL_BAD_TARGET","high",c);
    }
    if(p.hreflang!==undefined){
      for(const [lang,href] of Object.entries(p.hreflang)){
        let target;
        try{target=url(href,u);}catch{emit(u,"HREFLANG_INVALID","high",lang);continue;}
        const other=map.get(target);
        if(!other){emit(u,"HREFLANG_TARGET_UNVERIFIED","unknown",target);continue;}
        if(other.status!==200||other.indexable===false) emit(u,"HREFLANG_TARGET_BAD","high",target);
        if(other.hreflang!==undefined){
          const back=Object.values(other.hreflang).some(v=>{try{return url(v,target)===u;}catch{return false;}});
          if(!back) emit(u,"HREFLANG_NO_RETURN","high",target);
        }else emit(u,"HREFLANG_RETURN_UNVERIFIED","unknown",target);
      }
    }
    for(const k of ["title","canonical","indexable","robotsAllowed","hreflang"]) if(p[k]===undefined) emit(u,"OBSERVATION_MISSING","unknown",k);
  }
  findings.sort((a,b)=>JSON.stringify(a).localeCompare(JSON.stringify(b)));
  return {version:1,coverage:[...map.keys()].sort(),inputHash:hash(pages),findings};
}
export function gate(before,after){
  if(before.version!==1||after.version!==1||!Array.isArray(before.coverage)||!Array.isArray(after.coverage)||!Array.isArray(before.findings)||!Array.isArray(after.findings)) throw Error("Invalid audit report");
  const key=x=>JSON.stringify([x.url,x.code,x.detail]);
  const old=new Set(before.findings.filter(x=>x.severity==="high").map(key));
  const introduced=after.findings.filter(x=>x.severity==="high"&&!old.has(key(x)));
  const unknown=after.findings.filter(x=>x.severity==="unknown");
  const missing=before.coverage.filter(u=>!after.coverage.includes(u));
  return {pass:!introduced.length&&!unknown.length&&!missing.length,introduced,unknown,missing};
}
export function enqueue(state,job){
  if(typeof job.id!=="string"||!/^[a-zA-Z0-9._-]{1,100}$/.test(job.id)||job.type!=="seo-audit"||!Array.isArray(job.pages)) throw Error("Invalid job");
  const existing=state.jobs.find(j=>j.id===job.id);
  const inputHash=hash(job.pages);
  if(existing){if(existing.inputHash!==inputHash) throw Error("Job ID conflict");return false;}
  state.jobs.push({id:job.id,type:job.type,pages:job.pages,inputHash,status:"queued",attempts:0});
  return true;
}
export function run(state,now){
  const job=state.jobs.find(j=>j.status==="queued");
  if(!job)return null;
  job.attempts++;job.startedAt=now;
  try{
    const report={jobId:job.id,processedAt:now,...audit(job.pages),limitations:"Supplied observations only; no live crawl or index verification."};
    job.result={...report,reportHash:hash(report)};job.status="succeeded";
  }catch(e){job.status="failed";job.error=String(e.message);}
  job.finishedAt=now;return job;
}
