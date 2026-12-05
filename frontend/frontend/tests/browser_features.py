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
call('Runtime.enable')
call('Page.enable')
call('Emulation.setFocusEmulationEnabled', {'enabled': True})
call('Network.clearBrowserCookies')
size(390)
go('/signin')
email='features-'+uuid.uuid4().hex+'@example.org'
js("fetch('/api/auth/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({method:'email',email:"+json.dumps(email)+",password:'Fictional feature password!',displayName:'Hana'})}).then(r=>r.json())")
def visit(page):
    call('Page.navigate',{'url':base+'/dashboard'+('/'+page if page else '')})
    wait('location.pathname === '+json.dumps('/dashboard'+('/'+page if page else ''))+' && document.readyState === "complete" && !!document.querySelector(".feature-title") && document.querySelectorAll(".workspace-bottom a").length===5')
    wait('!document.querySelector(".workspace-consent button")?.disabled')
    js('window.pendingRequests=0;window.testFetch=window.fetch;window.fetch=async(...args)=>{window.pendingRequests++;try{return await window.testFetch(...args);}finally{window.pendingRequests--;}}')
def button(label):
    js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==='+json.dumps(label)+').click()')
def settle():
    wait('!window.pendingRequests')
    js('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
    wait('!Array.from(document.querySelectorAll("button")).some(b=>b.getAttribute("aria-busy")==="true")')
def form(values,index=0):
    for name,val in values.items():
        js('document.querySelectorAll("form")['+str(index)+'].elements.namedItem('+json.dumps(name)+').value='+json.dumps(val))
    js('document.querySelectorAll("form")['+str(index)+'].requestSubmit()')
    settle()
visit('')
button('Start demo workspace')
wait('!document.querySelector(".workspace-consent") && document.querySelectorAll(".workspace-bottom a").length===5')
check('document.querySelectorAll(".workspace-bottom a").length===5','Five primary mobile destinations')
for page in ['', 'circles','support','report','consultation','family','emergency','duress','incidents','guidelines','guide/digital','reading','assessment','space','permissions','languages','contacts','notifications','sos-settings','verification','messages','gatherings','ask','voice','sms','partner','studio','moderation','insights','saved']:
    visit(page)
    for width in (320,390,768,1440):
        size(width)
        assert js('document.documentElement.scrollWidth<=innerWidth'), 'Overflow: '+page+' '+str(width)
    if page in ('','support','emergency','circles'):
        shot('features-'+(page or 'home')+'-desktop')
        size(390)
        shot('features-'+(page or 'home')+'-mobile')
print('PASS 30 feature pages at 320, 390, 768, and 1440px',flush=True)
size(390)
visit('circle/0')
button('Join circle');settle()
visit('new-post/0')
form({'title':'Fictional check-in','body':'A sample question for the circle.'})
visit('circle/0')
check('document.body.textContent.includes("Fictional check-in")','Post appears inside its circle')
form({'body':'A reply under the question.'})
check('document.body.textContent.includes("A reply under the question.")','Replies remain beneath the circle post')
visit('verification');button('Simulate successful verification');settle()
visit('support');form({'from':'Bole','to':'Mexico','time':'19:00'},1)
button('Request buddy');settle();button('Simulate buddy accepting');settle()
visit('permissions')
# Allow simulated sharing using the permission card containing its label.
js('Array.from(document.querySelectorAll(".settings-list .card")).find(c=>c.textContent.includes("simulated buddy")).querySelector("button").click()');settle()
visit('support');button('Start demo walk');settle()
check('!!document.querySelector(".person-pin")','Accepted demo buddy appears on map')
button('Arrived · end walk');settle()
visit('sos-settings')
form({'method':'voice','phrase':'demo help phrase','interval':'30'})
visit('emergency')
click('input[type=checkbox]');button('Arm simulation')
# Controlled input is updated with the native setter + input event.
js('Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(document.querySelector(".feature-form input"),"demo help phrase");document.querySelector(".feature-form input").dispatchEvent(new Event("input",{bubbles:true}))')
button('Test phrase');settle()
check('document.body.textContent.includes("No message sent")','Voice trigger simulation records an honest non-delivery log')
button('End practice');settle()
visit('permissions')
js('Array.from(document.querySelectorAll(".settings-list .card")).find(c=>c.textContent.includes("incident diary")).querySelector("button").click()');settle()
visit('incidents')
form({'date':'2026-12-01','person':'Fictional alias','relationship':'Sample','category':'digital','place':'Demo','notes':'A structured fictional entry','witnesses':'','impact':'Sample impact','nextSteps':'Ask for support'})
check('document.body.textContent.includes("A structured fictional entry")','Structured incident saves with consent')
visit('ask');form({'message':'digital safety'})
check('document.body.textContent.includes("keyword-based guide")','Assistant returns a source-based guided demo response')
visit('report')
wait('Array.from(document.querySelectorAll("button")).some(b=>b.textContent.includes("Generate new code"))')
button('Generate new code');click('input[type=checkbox]')
form({'need':'legal','scenario':'online'})
wait('document.body.textContent.includes("Request status")')
code=js('document.querySelector(".recovery-input").value')
check('document.body.textContent.includes("received")','Support request received by connected API')
# Reviewer acts through separate reviewer credential; no account role elevation.
reviewer=os.environ.get('ADEY_REVIEWER_TEST_CODE')
if reviewer:
    js("(async()=>{const h={Authorization:'Bearer "+reviewer+"','Content-Type':'application/json'};const inbox=await fetch('/api/proxy/support/partner',{headers:h}).then(r=>r.json());const mine=await fetch('/api/proxy/support/request',{headers:{Authorization:'Bearer "+code+"'}}).then(r=>r.json());let r=await fetch('/api/proxy/support/partner/'+mine.id,{method:'PATCH',headers:h,body:JSON.stringify({action:'acknowledge',version:mine.version})}).then(r=>r.json());await fetch('/api/proxy/support/partner/'+mine.id,{method:'PATCH',headers:h,body:JSON.stringify({action:'offer',version:r.version,referral:'legal'})});})()")
    button('Refresh status');settle();wait('Array.from(document.querySelectorAll("button")).some(b=>b.textContent.trim()==="Accept referral")');click('input[type=checkbox]');button('Accept referral');settle();wait('document.body.textContent.includes("referral accepted")')
    check('document.body.textContent.includes("referral accepted")','Referral accepted through the connected journey')
# Quick exit should render only neutral cover UI, also on direct protected navigation.
click('.quick-exit')
wait('location.pathname==="/calendar" && !!document.querySelector(".period-cover")')
check('!document.querySelector(".workspace-bottom,.assistant-bubble") && !document.body.innerText.includes("Adey")','Quick exit shows only the period cover')
call('Page.navigate',{'url':base+'/dashboard/incidents'})
wait('location.pathname==="/calendar" && !!document.querySelector(".period-cover")')
button('Log period')
wait('!!document.querySelector(".period-grid button")')
click('.period-grid button')
wait('location.pathname==="/dashboard" && !!document.querySelector(".feature-title")')
print('PASS camouflage persists across protected navigation and unlocks via period day',flush=True)
# Exercise initial-load failure without leaving an indefinite skeleton.
js("window.originalFetch=window.fetch;window.fetch=(...args)=>String(args[0]).endsWith('/features')?Promise.reject(new TypeError('offline')):window.originalFetch(...args)")
# Existing API failure after a mutation leaves the control retryable.
button('Good');settle()
check('!!document.querySelector("[role=alert]")','Failed mutation shows an actionable error banner')
# A failed first workspace read must show an error rather than an endless skeleton.
script=call('Page.addScriptToEvaluateOnNewDocument',{'source':"const originalFetch=window.fetch;window.fetch=(...args)=>String(args[0]).endsWith('/features')?Promise.reject(new TypeError('offline')):originalFetch(...args);"})['identifier']
call('Page.navigate',{'url':base+'/dashboard'})
wait('!!document.querySelector("[role=alert]") && Array.from(document.querySelectorAll("button")).some(b=>b.textContent.includes("Try again"))')
call('Page.removeScriptToEvaluateOnNewDocument',{'identifier':script})
wait('!Array.from(document.querySelectorAll(".skeleton")).some(x=>x.checkVisibility())')
check('document.body.innerText.includes("Try again")','Initial API failure exits loading and offers retry')
assert not errors,errors
print('PASS no uncaught browser exceptions',flush=True)
ws.close()
