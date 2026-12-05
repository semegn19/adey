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

call('Runtime.enable');call('Page.enable');call('Emulation.setFocusEmulationEnabled',{'enabled':True});call('Network.clearBrowserCookies');size(320)
go('/dashboard/permissions')
check('location.pathname==="/dashboard/permissions" && !document.querySelector("input[type=password]")','Fresh browser opens deep link without sign-in')
identity=js('fetch("/api/auth/me").then(r=>r.json())')
assert identity['user']['email'].endswith('@preview.invalid')
check('!document.cookie.includes("adey_session")','Preview uses an HttpOnly isolated session')
def state(): return js('fetch("/api/features").then(r=>r.json())')
def command(cmd):
    return js('(async()=>{const s=await fetch("/api/features").then(r=>r.json());const r=await fetch("/api/features",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({synthetic:true,requestId:crypto.randomUUID(),version:s.version,command:'+json.dumps(cmd)+'})});if(!r.ok)throw Error("fixture "+r.status);return r.json()})()')
catalog=json.load(open('src/lib/ui-translations.json'))
def tr(text,lang): return text if lang=='en' else catalog[text][['am','om','ti','so'].index(lang)]
def settle():
    wait('!document.querySelector("button[aria-busy=true]") && !document.querySelector(".language-grid button:disabled")')
    js('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
def button(text):
    js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==='+json.dumps(text)+').click()')
def language(lang):
    go('/dashboard/languages')
    js('document.querySelectorAll(".language-grid button")['+str(['en','am','om','ti','so'].index(lang))+'].click()')
    wait('document.documentElement?.lang==='+json.dumps(lang))
    settle()
assert state()['consent'] is False
language('am')
assert state()['consent'] is False
check('document.querySelector(".workspace-consent").innerText.includes('+json.dumps(tr('Start demo workspace','am'))+')','Consent can be read in Amharic before starting')
go('/dashboard/emergency')
button(tr('SOS · start practice','am'))
wait('!!document.querySelector(".alert")')
check('document.body.innerText.includes('+json.dumps(tr('Start the demo workspace before saving changes.','am'))+')','Server validation error is translated')
button(tr('Start demo workspace','am'))
wait('!document.querySelector(".workspace-consent")')
command({'type':'permission','key':'storage','enabled':True})
command({'type':'join','circle':0})
for lang in ['en','am','om','ti','so']:
    language(lang)
    routes = ['', 'support','emergency','duress','incidents','guidelines','circle/0','space','sos-settings','studio','insights','sms','ask']
    if os.environ.get('ADEY_SKIP_SWEEP')=='1' or (lang=='en' and os.environ.get('ADEY_SKIP_EN_SWEEP')=='1'): routes=[]
    for route in routes:
        go('/dashboard'+('/'+route if route else ''))
        wait('document.documentElement?.lang==='+json.dumps(lang))
        for width in [320,390,1440]:
            size(width)
            check('document.documentElement.scrollWidth<=innerWidth',lang+' '+(route or 'home')+' '+str(width)+'px')
        size(320)
    go('/dashboard/sos-settings')
    js('const f=document.querySelector(".feature-form");f.querySelector("[name=method]").value="shake";f.requestSubmit()')
    wait('!document.querySelector(".feature-form fieldset:disabled")')
    assert state()['guards']['sos']['method']=='shake'
    go('/dashboard/new-post/0')
    title=tr('Your question',lang)+' - language test'
    js('document.querySelector("[name=title]").value='+json.dumps(title)+';document.querySelector("[name=body]").value="User content remains verbatim.";document.querySelector(".feature-form").requestSubmit()')
    wait('!document.querySelector(".feature-form fieldset:disabled")')
    assert state()['posts'][0]['title']==title
    go('/dashboard/circle/0')
    check('document.body.innerText.includes('+json.dumps(title)+')','User-authored content remains unchanged in '+lang)
    go('/dashboard/ask')
    button(tr('Health and wellbeing',lang))
    wait('document.querySelectorAll(".chat-message").length>=2')
    check('!document.querySelector(".chat-message:not(.chat-you)").innerText.includes("Here are reading options")' if lang!='en' else 'true','Assistant response language '+lang)
    command({'type':'clearAssistant'})
    go('/dashboard')
    click('.quick-exit')
    wait('location.pathname==="/calendar" && !!document.querySelector(".period-cover-card button") && document.documentElement?.lang==='+json.dumps(lang))
    wait('document.body?.innerText.includes('+json.dumps(tr('Log period',lang))+')')
    check('document.body.innerText.includes('+json.dumps(tr('Log period',lang))+')','Calendar retains '+lang)
    wait('!!document.querySelector(".period-cover-card button:not(:disabled)") && document.readyState==="complete"')
    button(tr('Log period',lang))
    wait('!!document.querySelector(".period-grid button")')
    check('document.documentElement.scrollWidth<=innerWidth','Calendar fits '+lang)
    click('.period-grid button')
    wait('location.pathname==="/dashboard" && !!document.querySelector(".feature-title")')
    wait('document.documentElement?.lang==='+json.dumps(lang))
    shot('preview-'+lang)
    assert state()['language']==lang
assert not errors,errors
print('PASS preview, five languages, native form values, calendar re-entry, and no runtime errors',flush=True)
ws.close()
