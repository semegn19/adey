import type { FeatureState, FeatureCommand } from "@/types/features";
import { canonicalTopic } from "./i18n";
import { copy, resources } from "./prototype-content";

export class FeatureError extends Error {
  constructor(
    public code: string,
    public status = 400,
  ) {
    super(code);
  }
}
export function initialFeatures(): FeatureState {
  return {
    demo: true,
    version: 0,
    expiresAt: Date.now() + 86_400_000,
    consent: false,
    language: "en",
    permissions: {
      storage: false,
      location: false,
      microphone: false,
      speech: false,
      sharing: false,
      statistics: false,
    },
    mood: null,
    assessment: [],
    joined: [],
    notifications: [],
    professional: false,
    bookmarks: [],
    posts: [0, 1, 2].map((circle) => ({
      id: `sample-${circle}`,
      circle,
      author: ["Liya", "Hana", "Mimi"][circle],
      title: copy[`p${circle + 1}title`]?.[0] ?? "A little space to talk",
      body:
        copy[`p${circle + 1}body`]?.[0] ??
        "What has helped you feel supported this week?",
      liked: false,
      saved: false,
      hidden: false,
      replies: [],
    })),
    threads: [],
    gatherings: [],
    verified: false,
    buddy: {
      phase: "idle",
      from: "",
      to: "",
      time: "",
      until: 0,
      incoming: true,
    },
    family: [],
    contacts: [],
    guards: {
      sos: { method: "button", phrase: "marigold", interval: 30, nearby: false },
      duress: {
        method: "button",
        phrase: "obsidian",
        interval: 30,
        nearby: false,
      },
    },
    emergency: { mode: "idle", events: [] },
    incidents: [],
    assistant: [],
    feedback: [],
    content: [],
    sms: [],
  };
}
const uid = () => crypto.randomUUID();
function item<T extends { id: string }>(items: T[], id: string): T {
  const result = items.find((x) => x.id === id);
  if (!result) throw new FeatureError("not_found", 404);
  return result;
}
function ensure(
  condition: unknown,
  code = "invalid_transition",
): asserts condition {
  if (!condition) throw new FeatureError(code);
}
function cap(items: unknown[], max = 100) {
  ensure(items.length < max, "demo_limit_reached");
}
export function expireActivities(state: FeatureState): FeatureState {
  const now = Date.now();
  if (state.buddy.phase === "active" && state.buddy.until <= now) {
    state.buddy.phase = "ended";
    state.buddy.until = 0;
  }
  for (const member of state.family)
    if (member.status === "sharing" && member.until <= now) {
      member.status = "stopped";
      member.until = 0;
    }
  if (
    state.emergency.mode !== "idle" &&
    (state.emergency.events[0]?.at ?? 0) + 900_000 < now
  )
    state.emergency.mode = "idle";
  return state;
}
export function applyFeatureCommand(
  state: FeatureState,
  c: FeatureCommand,
): FeatureState {
  if (c.type === "clearData" || (c.type === "consent" && !c.enabled))
    return {
      ...initialFeatures(),
      version: state.version,
      language: state.language,
    };
  if (c.type === "consent") {
    state.consent = true;
    return state;
  }
  // Language selection must work before agreeing to store demo content.
  if (c.type === "language") {
    state.language = c.value;
    return state;
  }
  ensure(state.consent, "consent_required");
  const now = Date.now();
  const stopSharing = () => {
    state.buddy.phase =
      state.buddy.phase === "active" ? "ended" : state.buddy.phase;
    state.buddy.until = 0;
    for (const m of state.family) {
      if (m.status === "sharing") m.status = "stopped";
      m.until = 0;
    }
  };
  switch (c.type) {
    case "permission":
      state.permissions[c.key] = c.enabled;
      if (!c.enabled && ["sharing", "location"].includes(c.key)) stopSharing();
      break;
    case "notification":
      ensure(state.joined.includes(c.circle), "join_circle_first");
      state.notifications = state.notifications.includes(c.circle)
        ? state.notifications.filter((x) => x !== c.circle)
        : [...state.notifications, c.circle];
      break;
    case "professional":
      state.professional = c.enabled;
      break;
    case "mood":
      state.mood = c.value;
      break;
    case "assessment":
      state.assessment = c.answers;
      break;
    case "join":
      state.joined = state.joined.includes(c.circle)
        ? state.joined.filter((x) => x !== c.circle)
        : [...state.joined, c.circle];
      break;
    case "post":
      ensure(state.joined.includes(c.circle), "join_circle_first");
      cap(state.posts);
      state.posts.unshift({
        id: uid(),
        circle: c.circle,
        author: "You",
        title: c.title,
        body: c.body,
        liked: false,
        saved: false,
        hidden: false,
        replies: [],
      });
      break;
    case "reply": {
      const p = item(state.posts, c.postId);
      ensure(state.joined.includes(p.circle), "join_circle_first");
      ensure(!p.hidden);
      cap(p.replies, 50);
      p.replies.push({ id: uid(), sender: "you", body: c.body, at: now });
      break;
    }
    case "postAction": {
      const p = item(state.posts, c.postId);
      if (c.action === "like") p.liked = !p.liked;
      if (c.action === "save") p.saved = !p.saved;
      if (c.action === "hide") p.hidden = true;
      if (c.action === "report") {
        cap(state.feedback);
        state.feedback.push({
          id: uid(),
          kind: "community",
          subject: p.id,
          body: "Post flagged for demo moderation.",
          status: "received",
        });
      }
      break;
    }
    case "bookmark":
      ensure(
        resources.some((r) => r.id === c.resource) ||
          state.content.some((r) => r.id === c.resource),
      );
      state.bookmarks = state.bookmarks.includes(c.resource)
        ? state.bookmarks.filter((x) => x !== c.resource)
        : [...state.bookmarks, c.resource];
      break;
    case "thread":
      cap(state.threads, 30);
      ensure(
        !state.threads.some((t) => t.person === c.person),
        "conversation_exists",
      );
      state.threads.push({
        id: uid(),
        person: c.person,
        professional: c.professional,
        status: c.professional ? "accepted" : "requested",
        messages: [],
      });
      break;
    case "threadAction": {
      const t = item(state.threads, c.id);
      if (c.action === "delete")
        state.threads = state.threads.filter((x) => x.id !== c.id);
      if (c.action === "accept-demo") {
        ensure(t.status === "requested");
        t.status = "accepted";
      }
      if (c.action === "block") t.status = "blocked";
      if (c.action === "report") {
        cap(state.feedback);
        state.feedback.push({
          id: uid(),
          kind: "community",
          subject: t.id,
          body: "Conversation flagged.",
          status: "received",
        });
      }
      break;
    }
    case "message": {
      const t = item(state.threads, c.id);
      ensure(t.status === "accepted");
      cap(t.messages);
      t.messages.push({ id: uid(), sender: "you", body: c.body, at: now });
      break;
    }
    case "demoReply": {
      const t = item(state.threads, c.id);
      ensure(t.status === "accepted" && t.messages.at(-1)?.sender === "you");
      cap(t.messages);
      t.messages.push({
        id: uid(),
        sender: "demo",
        body: t.professional
          ? "Demo professional: Thank you for starting this conversation. What kind of support would you like to explore?"
          : "Demo reply: Thank you for sharing. I’m listening.",
        at: now,
      });
      break;
    }
    case "gathering":
      ensure(new Date(c.date).getTime() > now, "date_in_past");
      cap(state.gatherings, 20);
      state.gatherings.push({
        id: uid(),
        title: c.title,
        date: c.date,
        link: c.link,
        joined: true,
      });
      break;
    case "rsvp": {
      const g = item(state.gatherings, c.id);
      g.joined = !g.joined;
      break;
    }
    case "verification":
      state.verified = true;
      break;
    case "buddyPlan":
      ensure(state.verified, "verification_required");
      ensure(c.from !== c.to, "different_destinations_required");
      ensure(state.buddy.phase !== "active");
      state.buddy = {
        ...state.buddy,
        phase: "matched",
        from: c.from,
        to: c.to,
        time: c.time,
        until: 0,
      };
      break;
    case "buddy": {
      const b = state.buddy;
      if (c.action === "request") {
        ensure(b.phase === "matched");
        b.phase = "requested";
      }
      if (c.action === "accept-demo") {
        ensure(b.phase === "requested");
        b.phase = "accepted";
      }
      if (c.action === "accept-incoming") {
        ensure(state.verified && b.incoming && b.phase !== "active");
        Object.assign(b, {
          phase: "accepted",
          from: "Bole",
          to: "Mexico",
          time: "19:00",
          incoming: false,
        });
      }
      if (c.action === "decline-incoming") b.incoming = false;
      if (c.action === "start") {
        ensure(b.phase === "accepted");
        ensure(state.permissions.sharing, "sharing_consent_required");
        b.phase = "active";
        b.until = now + 900_000;
      }
      if (c.action === "end") {
        ensure(b.phase === "active");
        b.phase = "ended";
        b.until = 0;
      }
      if (c.action === "reset" || c.action === "block") {
        b.phase = c.action === "block" ? "blocked" : "idle";
        b.until = 0;
        if (c.action === "block") b.incoming = false;
      }
      break;
    }
    case "familyInvite":
      cap(state.family, 12);
      state.family.push({
        id: uid(),
        name: c.name,
        status: "invited",
        until: 0,
      });
      break;
    case "family": {
      const m = item(state.family, c.id);
      if (c.action === "accept-demo") {
        ensure(m.status === "invited");
        m.status = "accepted";
      }
      if (c.action === "request") {
        ensure(["accepted", "stopped"].includes(m.status));
        m.status = "requested";
      }
      if (c.action === "consent-demo") {
        ensure(m.status === "requested");
        ensure(state.permissions.sharing, "sharing_consent_required");
        m.status = "sharing";
        m.until = now + 900_000;
      }
      if (c.action === "stop") {
        m.status = "stopped";
        m.until = 0;
      }
      if (c.action === "remove")
        state.family = state.family.filter((x) => x.id !== c.id);
      break;
    }
    case "contact":
      cap(state.contacts, 10);
      state.contacts.push({ id: uid(), name: c.name, phone: c.phone });
      break;
    case "removeContact":
      item(state.contacts, c.id);
      state.contacts = state.contacts.filter((x) => x.id !== c.id);
      break;
    case "guard":
      state.guards[c.mode] = {
        method: c.method,
        phrase: c.phrase,
        interval: c.interval,
        nearby: c.nearby,
      };
      break;
    case "emergency": {
      if (c.action === "stop") {
        state.emergency.mode = "idle";
        state.emergency.events.push({
          at: now,
          text: "Practice ended. No external alerts were sent.",
        });
        break;
      }
      if (c.action === "retry") ensure(state.emergency.mode !== "idle");
      else state.emergency = { mode: c.action, events: [] };
      cap(state.emergency.events, 100);
      state.emergency.events.push({
        at: now,
        text:
          state.emergency.mode === "duress"
            ? "Duress practice activated. Audio requires a separate device permission."
            : `SOS practice: ${state.contacts.length} saved contact(s); emergency services and nearby delivery are not connected. No message sent.`,
      });
      break;
    }
    case "incident": {
      ensure(state.permissions.storage, "storage_consent_required");
      if (c.entry.id) {
        const i = state.incidents.findIndex((x) => x.id === c.entry.id);
        ensure(i >= 0, "not_found");
        state.incidents[i] = { ...c.entry, id: c.entry.id };
      } else {
        cap(state.incidents, 50);
        state.incidents.push({ ...c.entry, id: uid() });
      }
      break;
    }
    case "removeIncident":
      item(state.incidents, c.id);
      state.incidents = state.incidents.filter((x) => x.id !== c.id);
      break;
    case "assistant": {
      cap(state.assistant, 98);
      state.assistant.push({
        id: uid(),
        body: c.message,
        sender: "you",
        at: now,
      });
      const terms = canonicalTopic(c.message)
        .toLocaleLowerCase()
        .split(/\s+/)
        .filter((w) => w.length > 2);
      const found = resources
        .filter((r) =>
          terms.some(
            (w) =>
              r.terms.includes(w) ||
              copy[r.title]?.some((label) => label.toLowerCase().includes(w)),
          ),
        )
        .slice(0, 3);
      const reply = found.length
        ? `These guides may help: ${found.map((r) => copy[r.title]?.[0]).join(", ")}. Explore Guidelines for more information.`
        : "Explore wellbeing, relationships, legal support, or online safety. Choose a topic to find guidance, or open Support to see support options.";
      state.assistant.push({ id: uid(), body: reply, sender: "demo", at: now });
      break;
    }
    case "clearAssistant":
      state.assistant = [];
      break;
    case "feedback":
      cap(state.feedback);
      state.feedback.push({
        id: uid(),
        kind: c.kind,
        subject: c.subject,
        body: c.body,
        status: "received",
      });
      break;
    case "content":
      ensure(state.professional, "professional_demo_required");
      cap(state.content, 30);
      state.content.push({
        id: uid(),
        title: c.title,
        body: c.body,
        url: c.url,
        format: c.format,
        status: "pending",
      });
      break;
    case "contentReview": {
      const entry = item(state.content, c.id);
      ensure(entry.status === "pending");
      entry.status = c.action === "approve-demo" ? "published" : "rejected";
      break;
    }
    case "moderate": {
      const f = item(state.feedback, c.id);
      ensure(f.kind === "community");
      f.status =
        c.action === "hide-demo" ? "hidden in demo" : "dismissed in demo";
      const p = state.posts.find((x) => x.id === f.subject);
      if (p && c.action === "hide-demo") p.hidden = true;
      break;
    }
    case "sms":
      cap(state.sms, 30);
      state.sms.push({
        choice: c.choice,
        reply: {
          menu: "ADEY demo: 1 Support · 2 Resources · 0 Exit",
          support:
            "Demo referral menu: legal, health, emotional, protection. No SMS is sent.",
          resources:
            "Open Guidelines in the app for the reviewed-source library. SMS delivery is not connected.",
          exit: "Demo session closed. SMS messages on a real shared phone would remain visible.",
        }[c.choice],
      });
      break;
    case "stopSharing":
      stopSharing();
      break;
  }
  return state;
}
