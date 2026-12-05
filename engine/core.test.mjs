import {test} from "node:test";
import assert from "node:assert/strict";
import {audit,gate,enqueue,run} from "./core.mjs";
const base=[{"url":"https://example.com/en","status":200,"title":"English","canonical":"https://example.com/en","indexable":true,"robotsAllowed":true,"hreflang":{"en":"https://example.com/en","tr":"https://example.com/tr"}},{"url":"https://example.com/tr","status":200,"title":"Türkçe","canonical":"https://example.com/tr","indexable":true,"robotsAllowed":true,"hreflang":{"en":"https://example.com/en","tr":"https://example.com/tr"}}];

test("clean observations",()=>assert.equal(audit(base).findings.length,0));
test("HTTP errors",()=>assert.ok(audit([{...base[0],status:404}]).findings.some(x=>x.code==="HTTP_STATUS")));
test("hreflang missing return",()=>assert.ok(audit([base[0],{...base[1],hreflang:{tr:base[1].url}}]).findings.some(x=>x.code==="HREFLANG_NO_RETURN")));
test("unobserved target is unknown",()=>assert.ok(audit([base[0]]).findings.some(x=>x.severity==="unknown")));
test("gate rejects regressions",()=>assert.equal(gate(audit(base),audit([{...base[0],status:404},base[1]])).pass,false));
test("gate rejects missing coverage",()=>assert.equal(gate(audit(base),audit([{...base[0],hreflang:{}}])).pass,false));
test("gate accepts identical clean reports",()=>assert.equal(gate(audit(base),audit(base)).pass,true));
test("invalid and duplicate observations",()=>{assert.throws(()=>audit([]));assert.throws(()=>audit([base[0],base[0]]));});
test("queue idempotency and evidence",()=>{const state={jobs:[]},job={id:"a",type:"seo-audit",pages:base};assert.equal(enqueue(state,job),true);assert.equal(enqueue(state,job),false);assert.throws(()=>enqueue(state,{...job,pages:[base[0]]}));const result=run(state,"now");assert.equal(result.status,"succeeded");assert.match(result.result.reportHash,/^[a-f0-9]{64}$/);assert.equal(run(state,"now"),null);});
test("failed jobs are recorded",()=>{const state={jobs:[]};enqueue(state,{id:"bad",type:"seo-audit",pages:[]});assert.equal(run(state,"now").status,"failed");});
