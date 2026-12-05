import { test } from 'node:test';
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base=process.env.ADEY_AUTH_TEST_URL;
if(!base||!['localhost','127.0.0.1','[::1]'].includes(new URL(base).hostname))throw Error('Use a disposable local test server.');
async function call(path,method='GET',body,cookie,origin=base){const response=await fetch(base+path,{method,redirect:'manual',headers:{Origin:origin,...(cookie?{Cookie:cookie}:{}),...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});return {status:response.status,data:await response.json(),cookie:response.headers.get('set-cookie')?.split(';')[0]};}
async function account(){const r=await call('/api/auth/register','POST',{method:'email',email:`feature-${randomUUID()}@example.org`,password:'Fictional feature test passphrase!'});assert.equal(r.status,201);return r.cookie;}
test('account-scoped feature workflows, consent, transitions, isolation, conflicts, and deletion',async()=>{
 assert.equal((await call('/api/features')).status,401);
 const a=await account(),b=await account();let state=(await call('/api/features','GET',undefined,a)).data;
 assert.equal(state.consent,false);
 async function command(command,status=200,version=state.version,requestId=randomUUID()){const r=await call('/api/features','POST',{command,version,requestId,synthetic:true},a);assert.equal(r.status,status,JSON.stringify(r.data));if(status===200)state=r.data;return r;}
 await command({type:'mood',value:'good'},400);
 await command({type:'consent',enabled:true});
 const csrf=await call('/api/features','POST',{command:{type:'mood',value:'good'},version:state.version,requestId:randomUUID(),synthetic:true},a,'https://untrusted.example');assert.equal(csrf.status,403);
 const extra=await call('/api/features','POST',{command:{type:'mood',value:'good'},version:state.version,requestId:randomUUID(),synthetic:true,userId:'someone-else'},a);assert.equal(extra.status,400);
 await command({type:'post',circle:0,title:'Fictional question',body:'Sample content only'},400);
 await command({type:'join',circle:0});
 const version=state.version,requestId=randomUUID(),post={type:'post',circle:0,title:'Fictional question',body:'A private sample post'};
 await command(post,200,version,requestId);const count=state.posts.length;
 await command(post,200,version,requestId);assert.equal(state.posts.length,count);
 await command({type:'mood',value:'good'},409,version);
 const p=state.posts[0];await command({type:'reply',postId:p.id,body:'A reply beneath this post'});assert.equal(state.posts[0].replies.length,1);
 await command({type:'postAction',postId:p.id,action:'report'});await command({type:'moderate',id:state.feedback[0].id,action:'hide-demo'});assert.equal(state.posts[0].hidden,true);
 await command({type:'thread',person:'Demo friend',professional:false});let thread=state.threads[0];await command({type:'message',id:thread.id,body:'Not accepted yet'},400);await command({type:'threadAction',id:thread.id,action:'accept-demo'});await command({type:'message',id:thread.id,body:'Fictional message'});await command({type:'demoReply',id:thread.id});await command({type:'threadAction',id:thread.id,action:'block'});await command({type:'message',id:thread.id,body:'Blocked message'},400);
 await command({type:'thread',person:'Demo professional',professional:true});thread=state.threads[1];await command({type:'demoReply',id:thread.id},400);await command({type:'message',id:thread.id,body:'I initiate this conversation'});await command({type:'demoReply',id:thread.id});
 await command({type:'buddyPlan',from:'Bole',to:'Mexico',time:'19:00'},400);await command({type:'verification',confirmed:true});await command({type:'buddyPlan',from:'Bole',to:'Mexico',time:'19:00'});await command({type:'buddy',action:'request'});await command({type:'buddy',action:'accept-demo'});await command({type:'buddy',action:'start'},400);await command({type:'permission',key:'sharing',enabled:true});await command({type:'buddy',action:'start'});assert.equal(state.buddy.phase,'active');
 await command({type:'familyInvite',name:'Demo family'});const family=state.family[0];await command({type:'family',id:family.id,action:'accept-demo'});await command({type:'family',id:family.id,action:'request'});await command({type:'family',id:family.id,action:'consent-demo'});assert.equal(state.family[0].status,'sharing');await command({type:'permission',key:'sharing',enabled:false});assert.equal(state.family[0].status,'stopped');assert.equal(state.buddy.phase,'ended');
 const entry={date:'2026-12-01',person:'Fictional person',relationship:'Sample relationship',category:'digital',place:'Sample place',notes:'Never real evidence',witnesses:'',impact:'Fictional impact',nextSteps:'Sample next steps'};await command({type:'incident',entry},400);await command({type:'permission',key:'storage',enabled:true});await command({type:'incident',entry});const incidentId=state.incidents[0].id;await command({type:'incident',entry:{...entry,id:incidentId,notes:'Updated fictional note'}});assert.equal(state.incidents.length,1);
 const other=(await call('/api/features','GET',undefined,b)).data;assert.equal(other.incidents.length,0);assert.equal(other.threads.length,0);assert.equal(other.posts.some(x=>x.id===p.id),false);
 const cross=await call('/api/features','POST',{command:{type:'removeIncident',id:incidentId},version:0,requestId:randomUUID(),synthetic:true},b);assert.equal(cross.status,400);
 await command({type:'contact',name:'Sample contact',phone:'+251911234567'});await command({type:'guard',mode:'sos',method:'voice',phrase:'help me',interval:30,nearby:true});await command({type:'emergency',action:'sos'});assert.match(state.emergency.events[0].text,/No message sent/);await command({type:'emergency',action:'retry'});await command({type:'emergency',action:'stop'});
 await command({type:'assistant',message:'online digital safety'});assert.equal(state.assistant.length,2);
 await command({type:'gathering',title:'Sample discussion',date:new Date(Date.now()+86400000).toISOString(),link:'https://meet.google.com/abc-defg-hij'});await command({type:'rsvp',id:state.gatherings[0].id});
 await command({type:'content',title:'Sample article',body:'Demo body',url:'https://example.org/article',format:'article'},400);await command({type:'professional',enabled:true});await command({type:'content',title:'Sample article',body:'Demo body',url:'https://example.org/article',format:'article'});await command({type:'contentReview',id:state.content[0].id,action:'approve-demo'});assert.equal(state.content[0].status,'published');
 await command({type:'language',value:'am'});await command({type:'sms',choice:'support'});await command({type:'clearData'});assert.equal(state.consent,false);assert.equal(state.incidents.length,0);assert.equal(state.contacts.length,0);assert.equal(state.threads.length,0);
 assert.equal((await call('/api/features','GET',undefined,b)).data.version,0);
});
