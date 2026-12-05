"""Browser auth checks. Requires Chrome CDP, websocket-client, and disposable local data.
ADEY_UI_TEST_URL=http://127.0.0.1:4302 ADEY_CDP_URL=http://127.0.0.1:9338 python3 tests/browser_auth.py
"""
import base64
import json
import os
import time
import urllib.request
from urllib.parse import urlparse
import uuid
import websocket

base = os.environ['ADEY_UI_TEST_URL']
if urlparse(base).hostname not in ('localhost', '127.0.0.1', '::1'):
    raise ValueError('Use an isolated loopback test server with disposable accounts.')
tabs = json.load(urllib.request.urlopen(os.environ['ADEY_CDP_URL'] + '/json'))
ws = websocket.create_connection(next(tab for tab in tabs if tab['type'] == 'page')['webSocketDebuggerUrl'], origin='http://localhost:9335')
serial = 0
errors = []
def call(method, params=None):
    global serial
    serial += 1
    ws.send(json.dumps({'id': serial, 'method': method, 'params': params or {}}))
    while True:
        message = json.loads(ws.recv())
        if message.get('method') == 'Runtime.exceptionThrown':
            errors.append(message)
        if message.get('id') == serial:
            if 'error' in message:
                raise RuntimeError(message['error'])
            return message.get('result', {})
def js(code):
    result = call('Runtime.evaluate', {'expression': code, 'returnByValue': True, 'awaitPromise': True})
    if result.get('exceptionDetails'):
        raise RuntimeError(result['exceptionDetails'])
    return result.get('result', {}).get('value')
def wait(code):
    end = time.monotonic() + 60
    while time.monotonic() < end:
        if js(code):
            return
        time.sleep(.08)
    raise AssertionError('Timed out: ' + code)
def check(code, label):
    assert js(code), label
    print('PASS', label, flush=True)
def click(selector):
    js('document.querySelector(' + json.dumps(selector) + ').click()')
def fill(data):
    for name, value in data.items():
        js('document.getElementById(' + json.dumps(name) + ').value=' + json.dumps(value))
def submit():
    js('document.querySelector("form").requestSubmit()')
def go(path):
    call('Page.navigate', {'url': base + path})
    wait('location.pathname === '+json.dumps(path)+' && document.readyState === "complete" && !!document.querySelector("main")')
    if path.startswith('/dashboard'):
        wait('!!document.querySelector(".feature-title")')
    if path in ('/signin', '/signup'):
        wait('!!document.querySelector("button[type=submit]") && !document.querySelector("button[type=submit]").disabled')
def size(width):
    call('Emulation.setDeviceMetricsOverride', {'width': width, 'height': 844, 'deviceScaleFactor': 1, 'mobile': width < 800})
def shot(name):
    with open('/tmp/adey-ui-' + name + '.png', 'wb') as output:
        output.write(base64.b64decode(call('Page.captureScreenshot', {'format': 'png'})['data']))
call('Runtime.enable'); call('Page.enable'); call('Emulation.setFocusEmulationEnabled', {'enabled': True});call('Network.clearBrowserCookies');size(390)
go('/signup')
email='connected-'+uuid.uuid4().hex+'@example.test';password='Connected account test password!'
fill({'email':email,'displayName':'Hana','password':password,'confirmPassword':password});submit()
wait('location.pathname==="/dashboard" && document.body.textContent.includes("Hana")')
check('!document.body.textContent.includes("Demo workspace")', 'Signed-in dashboard has no demo badge')
def button(label):
 js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==='+json.dumps(label)+').click()')
def api(command):
 return js('fetch("/api/community",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({requestId:crypto.randomUUID(),command:'+json.dumps(command)+'})}).then(async r=>({status:r.status,data:await r.json()}))')
def formvalues(values):
 for key,val in values.items():js('document.querySelector("form").elements.namedItem('+json.dumps(key)+').value='+json.dumps(val))
def consent_submit():
 js('document.querySelector("form input[type=checkbox]").checked=true;document.querySelector("form").requestSubmit()')
go('/dashboard/circle/0');wait('!!Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==="Join circle")');button('Join circle');wait('document.body.textContent.includes("Leave circle")')
go('/dashboard/new-post/0');formvalues({'title':'A new real conversation','body':'Hello from Hana in the connected browser test.'});consent_submit()
wait('location.pathname==="/dashboard/circle/0" && document.body.textContent.includes("A new real conversation")')
check('!document.body.textContent.includes("sample")','Circle displays real post without sample activity')
# Create a second real account through an independent HTTP session.
def external(path, body=None, cookie=None):
 req=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers={'Origin':base,**({'Content-Type':'application/json'} if body is not None else {}),**({'Cookie':cookie} if cookie else {})})
 with urllib.request.urlopen(req) as r:return json.load(r),r.headers.get('Set-Cookie')
b,bc=external('/api/auth/register',{'method':'email','email':'liya-'+uuid.uuid4().hex+'@example.test','password':password,'displayName':'Liya'});bc=bc.split(';')[0]
def peer(command):return external('/api/community',{'requestId':str(uuid.uuid4()),'command':command},bc)[0]
bstate,_=external('/api/community',cookie=bc)
go('/dashboard/member/'+b['user']['id']);button('Request a private conversation');wait('location.pathname.startsWith("/dashboard/conversation/")')
thread=js('location.pathname.split("/").at(-1)');peer({'type':'chatDecision','threadId':thread,'accept':True});wait('!!document.querySelector("textarea[name=message]")')
formvalues({'message':'Hi Liya, this message reaches your account.'});consent_submit();wait('document.querySelector(".connected-messages").textContent.includes("Hi Liya")')
peer({'type':'message','threadId':thread,'body':'Hi Hana, I can read it.','consent':True});wait('document.querySelector(".connected-messages").textContent.includes("Hi Hana")');shot('connected-chat')
print('PASS real cross-account post and chat flow',flush=True)
go('/dashboard/family');wait('!!document.querySelector("input[name=code]")');formvalues({'code':bstate['me']['code']});js('document.querySelector("form").requestSubmit()');wait('document.body.textContent.includes("Liya")')
bstate,_=external('/api/community',cookie=bc);connection=bstate['connections'][0]['id'];peer({'type':'invitationDecision','connectionId':connection,'accept':True});wait('document.body.textContent.includes("Share my location")')
call('Browser.grantPermissions',{'origin':base,'permissions':['geolocation']});call('Emulation.setGeolocationOverride',{'latitude':9.03,'longitude':38.74,'accuracy':10})
js('const f=Array.from(document.querySelectorAll("form")).find(f=>f.textContent.includes("Share my location"));f.querySelector("input[type=checkbox]").checked=true;f.requestSubmit()')
wait('document.body.textContent.includes("You are sharing your location")')
bstate,_=external('/api/community',cookie=bc);assert bstate['connections'][0]['position']['lat']==9.03
button('Stop all sharing');wait('!document.body.textContent.includes("You are sharing your location")')
bstate,_=external('/api/community',cookie=bc);assert bstate['connections'][0]['position'] is None
print('PASS browser GPS permission, upload, other-account access, and stop',flush=True)
# Language changes use the real preference API; verify every connected page at mobile and desktop widths.
for lang in ('en','am','om','ti','so'):
 js('fetch("/api/features").then(r=>r.json()).then(s=>fetch("/api/features",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({version:s.version,requestId:crypto.randomUUID(),synthetic:true,command:{type:"language",value:'+json.dumps(lang)+'}})}))')
 for page in ('circles','circle/0','messages','conversation/'+thread,'support','family'):
  go('/dashboard/'+page);wait('document.documentElement.lang==='+json.dumps(lang))
  for width in (320,390,1440):
   size(width);js('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))');check('document.documentElement.scrollWidth<=innerWidth',lang+' '+page+' fits '+str(width))
 size(390);shot('connected-family-'+lang)
assert not errors,errors
print('PASS connected UI in all five languages; no browser exceptions',flush=True)
