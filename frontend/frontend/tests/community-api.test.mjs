import { test } from "node:test";
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

const base = process.env.ADEY_COMMUNITY_TEST_URL;
if (base && !["localhost", "127.0.0.1", "[::1]"].includes(new URL(base).hostname)) throw new Error("Use a disposable loopback server.");
test(
  "real accounts: shared circles, consented chat and revocable location",
  { skip: !base },
  async () => {
    const accounts = [];
    async function call(path, { cookie, body, origin = base, method } = {}) {
      const response = await fetch(`${base}${path}`, {
        method: method || (body ? "POST" : "GET"),
        redirect: "manual",
        headers: {
          ...(cookie ? { Cookie: cookie } : {}),
          ...(body
            ? { "Content-Type": "application/json", Origin: origin }
            : {}),
        },
        body: body ? JSON.stringify(body) : undefined,
      });
      let data = null;
      try {
        data = await response.json();
      } catch {}
      return { response, data };
    }
    const guest = await call("/dashboard");
    assert.equal(guest.response.status, 307);
    assert.match(guest.response.headers.get("location"), /\/signin$/);
    assert.equal((await call("/api/community")).response.status, 401);
    for (const name of ["Hana", "Liya", "Other"]) {
      const email = `test-${randomUUID()}@example.test`,
        password = `Test-${randomUUID()}`;
      const registered = await call("/api/auth/register", {
        body: { method: "email", email, password, displayName: name },
      });
      assert.equal(registered.response.status, 201);
      const cookie = registered.response.headers
        .get("set-cookie")
        .split(";")[0];
      assert.match(registered.response.headers.get("set-cookie"), /httponly/i);
      accounts.push({ cookie, id: registered.data.user.id, email, password });
    }
    const [a, b, c] = accounts;
    const get = async (who, query = "") =>
      call(`/api/community${query}`, { cookie: who.cookie });
    const mutate = async (who, command, query = "", requestId = randomUUID()) =>
      call(`/api/community${query}`, {
        cookie: who.cookie,
        body: { requestId, command },
      });
    const ok = (result) => {
      assert.equal(result.response.status, 200, JSON.stringify(result.data));
      return result.data;
    };
    assert.equal(
      (await call("/signin", { cookie: a.cookie })).response.status,
      307,
    );
    let sa = ok(await get(a)),
      sb = ok(await get(b));
    assert.equal(sa.posts.length, 0);
    assert.equal(sa.threads.length, 0);
    assert.equal(sa.connections.length, 0);
    assert.equal(
      (
        await call("/api/community", {
          cookie: a.cookie,
          origin: "https://evil.invalid",
          body: {
            requestId: randomUUID(),
            command: { type: "join", circle: 0, joined: true },
          },
        })
      ).response.status,
      403,
    );
    assert.equal(
      (
        await mutate(a, {
          type: "post",
          circle: 0,
          title: "Hello",
          body: "Shared body",
          consent: true,
        })
      ).response.status,
      403,
    );
    ok(await mutate(a, { type: "join", circle: 0, joined: true }));
    ok(await mutate(b, { type: "join", circle: 0, joined: true }));
    const receipt = randomUUID(),
      post = {
        type: "post",
        circle: 0,
        title: `Hello ${randomUUID()}`,
        body: "Shared between real accounts",
        consent: true,
      };
    sa = ok(await mutate(a, post, "?circle=0", receipt));
    ok(await mutate(a, post, "?circle=0", receipt));
    const postId = sa.posts.find((p) => p.title === post.title).id;
    sb = ok(await get(b, "?circle=0"));
    assert.equal(sb.posts.filter((p) => p.title === post.title).length, 1);
    assert.equal(sb.posts.find((p) => p.id === postId).author.id, a.id);
    assert.ok(!JSON.stringify(sb).includes(a.email));
    ok(
      await mutate(b, {
        type: "reply",
        postId,
        body: "A real reply",
        consent: true,
      }),
    );
    assert.equal(
      ok(await get(a, "?circle=0")).posts.find((p) => p.id === postId)
        .replies[0].body,
      "A real reply",
    );
    assert.equal(
      (await mutate(b, { type: "deletePost", postId })).response.status,
      404,
    );
    sa = ok(await mutate(a, { type: "requestChat", memberId: b.id }));
    const threadId = sa.threads.find((t) => t.member.id === b.id).id;
    assert.equal(
      (await mutate(a, { type: "chatDecision", threadId, accept: true }))
        .response.status,
      409,
    );
    assert.equal(
      (
        await mutate(a, {
          type: "message",
          threadId,
          body: "Before consent",
          consent: true,
        })
      ).response.status,
      403,
    );
    assert.equal((await get(c, `?thread=${threadId}`)).response.status, 404);
    ok(await mutate(b, { type: "chatDecision", threadId, accept: true }));
    ok(
      await mutate(a, {
        type: "message",
        threadId,
        body: "Hello Liya",
        consent: true,
      }),
    );
    assert.equal(
      ok(await get(b, `?thread=${threadId}`)).messages.at(-1).body,
      "Hello Liya",
    );
    assert.equal(
      (
        await mutate(c, {
          type: "message",
          threadId,
          body: "Intruder",
          consent: true,
        })
      ).response.status,
      404,
    );
    ok(
      await mutate(b, {
        type: "message",
        threadId,
        body: "Hello Hana",
        consent: true,
      }),
    );
    assert.equal(
      ok(await get(a, `?thread=${threadId}`)).messages.at(-1).body,
      "Hello Hana",
    );
    sa = ok(await mutate(a, { type: "invite", code: sb.me.code }));
    const connectionId = sa.connections[0].id;
    assert.equal(
      (
        await mutate(a, {
          type: "invitationDecision",
          connectionId,
          accept: true,
        })
      ).response.status,
      409,
    );
    assert.equal(
      (
        await mutate(c, {
          type: "invitationDecision",
          connectionId,
          accept: true,
        })
      ).response.status,
      404,
    );
    assert.equal(
      (await mutate(a, { type: "startSharing", connectionId, consent: true }))
        .response.status,
      403,
    );
    ok(
      await mutate(b, {
        type: "invitationDecision",
        connectionId,
        accept: true,
      }),
    );
    const position = {
      type: "position",
      lat: 9.03,
      lng: 38.74,
      accuracy: 12,
      capturedAt: Date.now(),
    };
    assert.equal((await mutate(a, position)).response.status, 403);
    ok(await mutate(a, { type: "startSharing", connectionId, consent: true }));
    ok(await mutate(a, position));
    sb = ok(await get(b));
    assert.equal(sb.connections[0].position.lat, 9.03);
    assert.equal(sb.connections[0].sharingUntil, 0);
    assert.equal(ok(await get(c)).connections.length, 0);
    ok(await mutate(a, { type: "stopSharing" }));
    assert.equal(ok(await get(b)).connections[0].position, null);
    ok(await mutate(a, { type: "startSharing", connectionId, consent: true }));
    ok(await mutate(a, { ...position, capturedAt: Date.now() }));
    ok(await mutate(b, { type: "block", memberId: a.id }));
    assert.equal(ok(await get(a)).connections.length, 0);
    assert.equal(
      (
        await mutate(a, {
          type: "message",
          threadId,
          body: "After blocking",
          consent: true,
        })
      ).response.status,
      404,
    );
    assert.equal((await get(a, `?thread=${threadId}`)).response.status, 404);
    assert.equal(
      ok(await get(b, "?circle=0")).posts.some((p) => p.id === postId),
      false,
    );
    ok(await mutate(a, { type: "deletePost", postId }));
    for (const who of accounts) {
      assert.equal(
        (await call("/api/auth/logout", { cookie: who.cookie, body: {} }))
          .response.status,
        204,
      );
      assert.equal((await get(who)).response.status, 401);
    }
    const login = await call("/api/auth/login", {
      body: { method: "email", email: a.email, password: a.password },
    });
    assert.equal(login.response.status, 200);
    assert.equal(login.data.user.id, a.id);
  },
);
