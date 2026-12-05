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
for path in ('/', '/signin', '/signup', '/missing-page'):
    go(path)
    for width in (320, 390, 768, 1440):
        size(width)
        check('document.documentElement.scrollWidth <= innerWidth', path + ' fits ' + str(width) + 'px')
    if path == '/':
        shot('home-desktop')
        size(390)
        shot('home-mobile')
    if path == '/signin':
        shot('signin-desktop')
        size(390)
        shot('signin-mobile')
    if path == '/missing-page':
        check('document.querySelector("main").textContent.includes("Let’s find your way back")', 'Branded 404')
size(390)
go('/signup')
submit()
check('document.querySelectorAll("[aria-invalid=true]").length >= 2 && document.activeElement.id === "email"', 'Invalid submit labels errors and focuses the first field')
fill({'email':'hana-' + uuid.uuid4().hex + '@example.org', 'password':'A fictional test phrase!', 'confirmPassword':'different phrase'})
submit()
check('document.getElementById("confirmPassword-error").textContent.includes("don’t match")', 'Confirmation mismatch is blocked')
click('[aria-controls=password]')
check('document.getElementById("password").type === "text" && document.querySelector("[aria-controls=password]").getAttribute("aria-pressed") === "true"', 'Password visibility toggles accessibly')
click('[aria-controls=password]')
check('document.getElementById("password").type === "password"', 'Password can be hidden again')
email = 'hana-' + uuid.uuid4().hex + '@example.org'
password = 'A fictional test phrase!'
fill({'email':email, 'displayName':'Hana', 'password':password, 'confirmPassword':password})
js('window.originalFetch=window.fetch; window.mutations=0; window.fetch=async (...args)=>{if(String(args[0]).includes("/auth/register")){window.mutations++;await new Promise(r=>setTimeout(r,700));}return window.originalFetch(...args)}')
submit()
check('document.querySelector("button[type=submit]").disabled && document.querySelector("button[type=submit]").textContent.includes("Creating")', 'Pending submission disables the form and shows loading text')
submit()
wait('location.pathname === "/dashboard" && document.body.textContent.includes("Hana") && !!document.querySelector(".feature-title")')
check('window.mutations === 1', 'Double submit creates only one request')
check('!document.cookie.includes("session") && !Object.keys(localStorage).some(k=>/token|session/i.test(k))', 'Session token is not exposed to page JavaScript')
go('/dashboard/space')
check('document.body.textContent.includes(' + json.dumps(email) + ')', 'Account page displays the registered account')
go('/dashboard/space')
js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==="Sign out").click()')
wait('location.pathname === "/signin" && !!document.querySelector("form") && !document.querySelector("button[type=submit]").disabled')
fill({'email':email,'password':'incorrect'})
submit()
wait('!!document.querySelector("[role=alert]")')
check('document.querySelector("[role=alert]").textContent.includes("couldn’t sign you in") && document.activeElement.getAttribute("role") === "alert"', 'Failed sign-in shows and focuses a useful error banner')
def unlock_calendar():
    wait('location.pathname === "/calendar" && !!document.querySelector(".period-cover-card button:not(:disabled)")')
    click('.period-cover-card button')
    wait('!!document.querySelector(".period-grid button")')
    click('.period-grid button')
    wait('location.pathname === "/dashboard" && !!document.querySelector(".feature-title")')
fill({'password':password})
submit()
unlock_calendar()
print('PASS email registration, login, camouflage open, and logout', flush=True)
go('/dashboard/space')
js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==="Sign out").click()')
wait('location.pathname === "/signin"')
go('/signup')
click('input[value=phone]')
wait('!!document.getElementById("phoneNumber")')
fill({'phoneNumber':'0911234567','password':password,'confirmPassword':password})
submit()
check('!!document.getElementById("phoneNumber-error")', 'Local phone number requires an international prefix')
phone = '+2519' + str(time.time_ns())[-8:]
fill({'phoneNumber':phone})
submit()
wait('location.pathname === "/dashboard" && !!document.querySelector(".feature-title")')
go('/dashboard/space')
js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==="Sign out").click()')
wait('location.pathname === "/signin" && !!document.querySelector("form") && !document.querySelector("button[type=submit]").disabled')
click('input[value=phone]')
fill({'phoneNumber':phone,'password':password})
submit()
unlock_calendar()
print('PASS phone registration and login', flush=True)
go('/dashboard/space')
js('Array.from(document.querySelectorAll("button")).find(b=>b.textContent.trim()==="Sign out").click()')
wait('location.pathname === "/signin" && !!document.querySelector("form") && !document.querySelector("button[type=submit]").disabled')
click('input[value=email]')
js('window.fetch=()=>Promise.reject(new TypeError("Failed to fetch"))')
fill({'email':email,'password':password})
submit()
wait('!!document.querySelector("[role=alert]")')
check('document.querySelector("[role=alert]").textContent.includes("connection") && !document.querySelector("button[type=submit]").disabled', 'Network failure leaves an actionable banner and retry enabled')
assert not errors, errors
print('PASS no uncaught browser exceptions', flush=True)
ws.close()
