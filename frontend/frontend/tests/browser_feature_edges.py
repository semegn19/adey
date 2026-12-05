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
    end = time.monotonic() + 15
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
call('Runtime.enable');call('Page.enable');call('Emulation.setFocusEmulationEnabled',{'enabled':True});call('Network.clearBrowserCookies');size(390)
go('/signin')
email='edges-'+uuid.uuid4().hex+'@example.org'
r=js("fetch('/api/auth/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({method:'email',email:"+json.dumps(email)+",password:'Fictional edge test passphrase!'})}).then(r=>r.json())")
assert 'user' in r,r
def command(command):
    r=js("(async()=>{const state=await fetch('/api/features').then(r=>r.json());const response=await fetch('/api/features',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({command:"+json.dumps(command)+",version:state.version,requestId:crypto.randomUUID(),synthetic:true})});if(!response.ok)throw Error('Test fixture request failed: '+response.status);return response.json();})()")
    return r
command({'type':'consent','enabled':True})
command({'type':'professional','enabled':True})
s=command({'type':'content','title':'Fictional professional reading','body':'A demo article awaiting human-review rehearsal.','url':'https://example.org/demo','format':'article'})
command({'type':'contentReview','id':s['content'][0]['id'],'action':'approve-demo'})
go('/dashboard')
check('document.body.innerText.includes("Fictional professional reading")','Approved professional content appears in Home reading')
command({'type':'postAction','postId':'sample-0','action':'save'})
go('/dashboard/saved')
check('document.body.innerText.toLowerCase().includes("saved circle conversation")','Saved posts are reachable from My Space')
command({'type':'guard','mode':'sos','method':'button','phrase':'help me','interval':15,'nearby':False})
command({'type':'emergency','action':'sos'})
go('/dashboard/emergency')
end=time.monotonic()+24
while time.monotonic()<end:
    if js('document.querySelectorAll(".timeline li").length>=2'):
        break
    time.sleep(.2)
check('document.querySelectorAll(".timeline li").length>=2','SOS practice retries at its configured foreground interval')
command({'type':'emergency','action':'stop'})
command({'type':'emergency','action':'duress'})
s=command({'type':'emergency','action':'retry'})
assert s['emergency']['events'][-1]['text'].startswith('Duress'),s['emergency']
command({'type':'emergency','action':'stop'})
command({'type':'permission','key':'microphone','enabled':True})
go('/dashboard/duress')
js('window.testTrackStopped=false;navigator.mediaDevices.getUserMedia=async()=>({getTracks:()=>[{stop:()=>{window.testTrackStopped=true}}]});window.MediaRecorder=function(){throw new Error("simulated unsupported recorder")};')
js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==="Start device recording").click()')
wait('window.testTrackStopped')
check('document.body.innerText.includes("Microphone access was denied or unavailable")','Recorder setup failure releases the acquired microphone track')
command({'type':'permission','key':'location','enabled':True})
go('/dashboard/support')
js('window.testWatchStopped=false;navigator.geolocation.watchPosition=(success)=>{window.testLocationSuccess=success;return 7;};navigator.geolocation.clearWatch=()=>{window.testWatchStopped=true;};')
js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.includes("Show nearest sample")).click()')
res=js('(()=>{Object.defineProperty(document,"hidden",{configurable:true,get:()=>true});document.dispatchEvent(new Event("visibilitychange"));window.testLocationSuccess({coords:{latitude:9.01,longitude:38.77,accuracy:10}});return {stopped:window.testWatchStopped,leaked:document.body.innerText.includes("Device position updated")};})()')
assert res['stopped'] and not res['leaked'], 'Hiding the page stops location and ignores late callbacks'
print('PASS Hiding the page stops location and ignores late callbacks', flush=True)
wait('location.pathname==="/calendar" && !!document.querySelector(".period-cover-card button:not(:disabled)")')
click('.period-cover-card button')
wait('!!document.querySelector(".period-grid button")')
click('.period-grid button')
wait('location.pathname==="/dashboard" && !!document.querySelector(".feature-title")')
command({'type':'language','value':'am'})
go('/dashboard')
size(320)
check('document.documentElement.lang==="am" && document.documentElement.scrollWidth<=innerWidth','Amharic navigation fits a 320px viewport')
assert not errors,errors
print('PASS publishing, saved posts, timed retry, device cleanup, and language checks',flush=True)
ws.close()
