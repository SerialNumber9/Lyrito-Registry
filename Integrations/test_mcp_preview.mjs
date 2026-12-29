import {test} from 'node:test';
import assert from 'node:assert/strict';
import {cases} from '../public/mcp-preview/cases.mjs';
import {operatorFor,reviewFor} from '../public/mcp-preview/evidence.mjs';

const pin = cases.github;
const now = Date.parse('2026-12-29T08:30Z');
const time = h => new Date(now - h*3600000).toISOString();
const row = {url:pin.url,server:pin.server,package:pin.name,sha256:pin.digest,
  evidence:{status:'matched',tier:'first-party',readAt:time(3),generatedAt:time(2),relativeTo:'GitHub'}};
const feed = {schemaVersion:1,license:'CC0-1.0',source:'https://mcporigin.dev/',builtAt:time(1),entries:[row]};
const report = {name:pin.name,kind:pin.kind,repo_url:pin.repo,version_digest:pin.digest,
  report_url:'https://serialnumber9.github.io/Lyrito-Registry/reports/'+pin.id+'/',availability:'listed',scan:'PASS'};
const check = (item = row, extra = {}) => operatorFor(pin,pin.url,{...feed,entries:[item],...extra},now);
test('exact URL keeps observation and publication dates distinct',()=>{
  assert.deepEqual(check(),{status:'first-party',relativeTo:'GitHub',readAt:time(3),generatedAt:time(2)});
  assert.equal(reviewFor(pin,pin.url,report),'PASS');
});
test('no evidence follows a URL change',()=>{
  const url=pin.url.slice(0,-1);
  assert.deepEqual(operatorFor(pin,url,feed,now),{status:'changed'});
  assert.equal(reviewFor(pin,url,report),'changed');
});
test('mismatched and duplicate records cannot claim attribution',()=>{
  for (const key of ['package','url','server','sha256']) assert.deepEqual(check({...row,[key]:'different'}),{status:'unavailable'});
  assert.deepEqual(check(row,{entries:[row,row]}),{status:'ambiguous'});
});
test('404 differs from a missing snapshot',()=>{
  const a=cases.azure;
  const azure={url:a.url,server:a.server,package:a.name,sha256:a.digest,evidence:{status:'not_found'}};
  assert.deepEqual(operatorFor(a,a.url,{...feed,entries:[azure]},now),{status:'not_found'});
  assert.deepEqual(operatorFor(a,a.url,null,now),{status:'unavailable'});
});
test('expired, future and malformed dates suppress attribution',()=>{
  for (const builtAt of [time(73),time(-1),'invalid']) assert.deepEqual(check(row,{builtAt}),{status:'stale'});
  for (const fields of [{generatedAt:time(73)},{readAt:time(169)},{readAt:null}])
    assert.deepEqual(check({...row,evidence:{...row.evidence,...fields}}),{status:'stale'});
});
test('retain warnings and do not inherit first-party fields',()=>{
  for (const tier of ['warning','unconfirmed']) {
    const result=check({...row,evidence:{...row.evidence,tier}});
    assert.deepEqual(result,{status:tier,generatedAt:time(2)});
  }
});
test('non-current or different releases never retain PASS',()=>{
  for (const key of ['kind','name','repo_url','version_digest','report_url'])
    assert.equal(reviewFor(pin,pin.url,{...report,[key]:'other'}),'unavailable');
  for (const availability of ['archived','withdrawn','quarantined'])
    assert.equal(reviewFor(pin,pin.url,{...report,availability}),availability);
  assert.equal(reviewFor(pin,pin.url,{...report,scan:'BLOCK'}),'BLOCK');
});
