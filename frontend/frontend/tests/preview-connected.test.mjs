import { test } from 'node:test';
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
const base = process.env.ADEY_AUTH_TEST_URL;
if (!base || !['localhost', '127.0.0.1', '[::1]'].includes(new URL(base).hostname)) throw Error('Use a disposable loopback server.');
const enabled = process.env.ADEY_PREVIEW_EXPECT_ENABLED === 'true';
async function call(path, { cookie, body, method = body ? 'POST' : 'GET', origin = true } = {}) {
  const response = await fetch(base + path, {
    method, redirect: 'manual',
    headers: { ...(cookie ? { Cookie: cookie } : {}), ...(origin ? { Origin: new URL(base).origin } : {}), ...(body ? { 'Content-Type': 'application/json' } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: response.status, body: await response.json().catch(() => null), cookie: response.headers.get('set-cookie')?.split(';')[0], headers: response.headers };
}
test('local review keeps auth checks and supports two-person community, chat and location consent', async () => {
  for (const path of ['/api/features', '/api/community', '/api/places?lat=9&lng=38']) assert.equal((await call(path)).status, 401);
  const gate = await call('/dashboard/family');
  assert.equal(gate.status, 307);
  assert.equal(new URL(gate.headers.get('location'), base).pathname, enabled ? '/preview' : '/signin');
  const first = await call('/api/auth/preview', { method: 'POST' });
  if (!enabled) {
    assert.equal(first.status, 404);
    assert.equal(first.cookie, undefined);
    return;
  }
  assert.equal(first.status, 201);
  assert.match(first.headers.get('set-cookie'), /HttpOnly/i);
  assert.equal((await call('/api/auth/preview', { method: 'POST', origin: false })).status, 403);
  const second = await call('/api/auth/preview', { method: 'POST' });
  assert.equal(second.status, 201);
  assert.notEqual(first.body.user.id, second.body.user.id);
  assert.equal((await call('/api/auth/preview', { method: 'POST', cookie: first.cookie })).body.user.id, first.body.user.id);
  for (const path of ['/signin', '/signup']) {
    const redirect = await call(path, { cookie: first.cookie });
    assert.equal(redirect.status, 307);
    assert.equal(new URL(redirect.headers.get('location'), base).pathname, '/dashboard');
  }
  const snapshot = async (actor, query = '') => {
    const r = await call('/api/community' + query, { cookie: actor.cookie });
    assert.equal(r.status, 200, JSON.stringify(r.body)); return r.body;
  };
  const mutate = async (actor, command) => {
    const r = await call('/api/community', { cookie: actor.cookie, body: { requestId: randomUUID(), command } });
    assert.equal(r.status, 200, JSON.stringify(r.body)); return r.body;
  };
  const a = await snapshot(first), b = await snapshot(second);
  assert.equal(a.me.id, first.body.user.id);
  await mutate(first, { type: 'join', circle: 0, joined: true });
  const title = 'Preview review ' + randomUUID();
  await mutate(first, { type: 'post', circle: 0, title, body: 'Fictional review content', consent: true });
  const shared = (await snapshot(second, '?circle=0')).posts.find(p => p.title === title);
  assert.ok(shared, 'The other preview session should see shared posts');
  await mutate(second, { type: 'join', circle: 0, joined: true });
  await mutate(second, { type: 'reply', postId: shared.id, body: 'Fictional reply', consent: true });
  assert.equal((await snapshot(first, '?circle=0')).posts.find(p => p.id === shared.id).replies.length, 1);
  const requested = await mutate(first, { type: 'requestChat', memberId: b.me.id });
  const thread = requested.threads.find(t => t.member.id === b.me.id);
  const denied = await call('/api/community', { cookie: first.cookie, body: { requestId: randomUUID(), command: { type: 'message', threadId: thread.id, body: 'Before acceptance', consent: true } } });
  assert.notEqual(denied.status, 200);
  await mutate(second, { type: 'chatDecision', threadId: thread.id, accept: true });
  await mutate(first, { type: 'message', threadId: thread.id, body: 'Accepted preview message', consent: true });
  assert.equal((await snapshot(second, '?thread=' + thread.id)).messages[0].body, 'Accepted preview message');
  const invitation = await mutate(first, { type: 'invite', code: b.me.code });
  const connection = invitation.connections.find(c => c.member.id === b.me.id);
  await mutate(second, { type: 'invitationDecision', connectionId: connection.id, accept: true });
  assert.equal((await snapshot(second)).connections[0].position, null);
  await mutate(first, { type: 'startSharing', connectionId: connection.id, consent: true });
  await mutate(first, { type: 'position', lat: 9, lng: 38, accuracy: 10, capturedAt: Date.now() });
  assert.equal((await snapshot(second)).connections[0].position.lat, 9);
  let state = (await call('/api/features', { cookie: first.cookie })).body;
  async function feature(command) {
    const r = await call('/api/features', { cookie: first.cookie, body: { requestId: randomUUID(), version: state.version, synthetic: true, command } });
    assert.equal(r.status, 200, JSON.stringify(r.body)); state = r.body;
  }
  for (const language of ['en', 'am', 'om', 'ti', 'so']) {
    await feature({ type: 'language', value: language }); assert.equal(state.language, language);
  }
  assert.equal((await call('/api/features', { cookie: second.cookie })).body.language, 'en');
  await feature({ type: 'consent', enabled: true });
  await feature({ type: 'stopSharing' });
  assert.equal((await snapshot(second)).connections[0].position, null);
  await mutate(first, { type: 'startSharing', connectionId: connection.id, consent: true });
  await mutate(first, { type: 'position', lat: 9, lng: 38, accuracy: 10, capturedAt: Date.now() });
  assert.equal((await call('/api/auth/logout', { cookie: first.cookie, method: 'POST' })).status, 204);
  assert.equal((await call('/api/community', { cookie: first.cookie })).status, 401);
  const stopped = (await snapshot(second)).connections[0];
  assert.equal(stopped.position, null); assert.equal(stopped.receivingUntil, 0);
  assert.equal((await call('/api/community', { cookie: second.cookie, origin: false, body: { requestId: randomUUID(), command: { type: 'stopSharing' } } })).status, 403);
});
