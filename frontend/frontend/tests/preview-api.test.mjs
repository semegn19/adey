import {test} from 'node:test';
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
const base=process.env.ADEY_AUTH_TEST_URL;
if(!base || !['localhost','127.0.0.1','[::1]'].includes(new URL(base).hostname))throw Error('Use a disposable loopback test server.');
const enabled=process.env.ADEY_PREVIEW_EXPECT_ENABLED==='true';
async function call(path,{cookie,body,origin=true,method=body?'POST':'GET'}={}) {
 const r=await fetch(base+path,{method,redirect:'manual',headers:{...(cookie?{Cookie:cookie}:{}),...(origin?{Origin:base}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
 return {status:r.status,body:await r.json().catch(()=>null),cookie:r.headers.get('set-cookie')?.split(';')[0],headers:r.headers};
}
test('preview entry is local-development-only and API sessions remain isolated',async()=>{
 assert.equal((await call('/api/features')).status,401);
 const entry=await call('/api/auth/preview',{method:'POST'});
 if(!enabled){assert.equal(entry.status,404);assert.equal(entry.cookie,undefined);return;}
 assert.equal(entry.status,201);assert.match(entry.headers.get('set-cookie'),/HttpOnly/i);
 const cookie=entry.cookie;
 assert.equal((await call('/api/auth/preview',{method:'POST',origin:false})).status,403);
 const same=await call('/api/auth/preview',{method:'POST',cookie});
 assert.equal(same.body.user.id,entry.body.user.id);
 const other=await call('/api/auth/preview',{method:'POST'});
 assert.notEqual(other.body.user.id,entry.body.user.id);
 const first=await call('/api/features',{cookie});
 assert.equal(first.body.consent,false);
 let version=first.body.version;
 async function act(command){const r=await call('/api/features',{cookie,body:{synthetic:true,command,version,requestId:randomUUID()}});if(r.status===200)version=r.body.version;return r;}
 for(const language of ['en','am','om','ti','so']) {
   const r=await act({type:'language',value:language});assert.equal(r.status,200);assert.equal(r.body.language,language);assert.equal(r.body.consent,false);
 }
 assert.equal((await act({type:'mood',value:'good'})).status,400);
 assert.equal((await act({type:'consent',enabled:true})).status,200);
 assert.equal((await act({type:'mood',value:'good'})).body.mood,'good');
 const second=await call('/api/features',{cookie:other.cookie});assert.equal(second.body.mood,null);assert.equal(second.body.language,'en');
 assert.equal((await act({type:'clearData'})).body.language,'so');
 assert.equal((await call('/api/proxy/support/config',{cookie})).status,200);
});
