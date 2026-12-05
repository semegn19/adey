"use client";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { apiClient, ApiError } from "@/lib/api-client";
import {
  Empty,
  Field,
  Go,
  Notice,
  Title,
  download,
  value,
} from "./shared";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import type { GroupSessionDetail, GroupSessionSummary } from "@/types/phase3";

export function GatheringsFeature() {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { user } = useAuth();
  const [sessions, setSessions] = useState<GroupSessionSummary[] | null>(null);
  const [details, setDetails] = useState<Record<string, GroupSessionDetail>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await apiClient.gatherings.list(language);
      setSessions(res.sessions);
      setError(null);
    } catch {
      setError("Group sessions could not be loaded.");
    }
  }, [language]);

  useEffect(() => {
    let cancelled = false;
    queueMicrotask(() => {
      if (!cancelled) void load();
    });
    return () => {
      cancelled = true;
    };
  }, [load, user?.id]);

  async function register(sessionId: string) {
    setBusyId(sessionId);
    setError(null);
    try {
      await apiClient.gatherings.register(sessionId);
      const { detail } = await apiClient.gatherings.detail(sessionId, language);
      setDetails((prev) => ({ ...prev, [sessionId]: detail }));
      await load();
    } catch (e) {
      if (e instanceof ApiError && e.code === "sign_in_required") {
        setError("Please sign in with a registered account to continue.");
      } else {
        setError("Could not register for this gathering.");
      }
    } finally {
      setBusyId(null);
    }
  }

  async function openDetail(sessionId: string) {
    setBusyId(sessionId);
    setError(null);
    try {
      const { detail } = await apiClient.gatherings.detail(sessionId, language);
      setDetails((prev) => ({ ...prev, [sessionId]: detail }));
    } catch {
      setError("Could not load gathering link.");
    } finally {
      setBusyId(null);
    }
  }

  const isVerifiedPro = Boolean(user?.roles.includes("verified_professional"));

  return (
    <>
      <Title
        title={tr("Community gatherings")}
        description={tr("Scheduled group discussions hosted by verified professionals.")}
      >
        <Go page="circles">{tr("Back to circles")}</Go>
      </Title>
      <Notice>
        {tr(
          "Meeting links remain hidden until you register and are eligible to join.",
        )}
      </Notice>
      {error && <Alert>{tr(error)}</Alert>}
      {isVerifiedPro && (
        <Card>
          <h2>{tr("Schedule a gathering")}</h2>
          <form
            className="feature-form"
            onSubmit={async (event) => {
              event.preventDefault();
              const form = event.currentTarget;
              const f = new FormData(form);
              setBusyId("create");
              setError(null);
              try {
                await apiClient.gatherings.create({
                  title: value(f, "title"),
                  scheduledAt: new Date(value(f, "date")).toISOString(),
                  meetingUrl: value(f, "link"),
                  eligibilityPolicy: "open_registered",
                });
                form.reset();
                await load();
              } catch {
                setError("Could not schedule gathering.");
              } finally {
                setBusyId(null);
              }
            }}
          >
            <Field name="title" label={tr("Topic")} required maxLength={120} />
            <Field
              name="date"
              label={tr("Date and time")}
              type="datetime-local"
              required
            />
            <Field
              name="link"
              label={tr("Meeting link (HTTPS)")}
              type="url"
              required
            />
            <Button type="submit" loading={busyId === "create"}>
              {tr("Save gathering")}
            </Button>
          </form>
        </Card>
      )}
      {sessions === null ? (
        <Skeleton label={tr("Loading your space…")} />
      ) : sessions.length === 0 ? (
        <Empty>{tr("No gatherings scheduled yet.")}</Empty>
      ) : (
        sessions.map((g) => {
          const detail = details[g.id];
          const eligible =
            g.my_participation_status === "registered" ||
            g.my_participation_status === "invited";
          return (
            <Card key={g.id}>
              <span className="eyebrow">
                @{g.host_pseudonym} · {tr.label(g.eligibility_policy)}
              </span>
              <h2>{g.title.text}</h2>
              {g.description.text && <p>{g.description.text}</p>}
              <p>
                {new Date(g.scheduled_at).toLocaleString(tr.locale)} · {g.duration_mins}{" "}
                {tr("min")}
              </p>
              {detail?.meeting_url && (
                <a
                  className="feature-link"
                  href={detail.meeting_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  referrerPolicy="no-referrer"
                >
                  {tr("Open meeting link ↗")}
                </a>
              )}
              <div className="action-row">
                {!user?.isGuest && !eligible && g.eligibility_policy !== "invite_only" && (
                  <Button
                    loading={busyId === g.id}
                    disabled={busyId !== null}
                    onClick={() => void register(g.id)}
                  >
                    {g.my_participation_status === "pending"
                      ? tr("Pending approval")
                      : tr("Join gathering")}
                  </Button>
                )}
                {eligible && !detail?.meeting_url && (
                  <Button
                    variant="secondary"
                    loading={busyId === g.id}
                    onClick={() => void openDetail(g.id)}
                  >
                    {tr("Reveal meeting link")}
                  </Button>
                )}
                {user?.isGuest && (
                  <Go page="space">{tr("Sign in to join gatherings")}</Go>
                )}
                <Button
                  variant="secondary"
                  onClick={() => {
                    const escape = (s: string) =>
                      s
                        .replace(/\\/g, "\\\\")
                        .replace(/\n/g, "\\n")
                        .replace(/,/g, "\\,")
                        .replace(/;/g, "\\;");
                    const iso = new Date(g.scheduled_at)
                      .toISOString()
                      .replace(/[-:]/g, "")
                      .replace(/\.\d{3}/, "");
                    download(
                      `BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Adey//Gatherings//EN\r\nBEGIN:VEVENT\r\nUID:${g.id}\r\nDTSTAMP:${iso}\r\nDTSTART:${iso}\r\nSUMMARY:${escape(g.title.text)}\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n`,
                      "adey-gathering.ics",
                      "text/calendar",
                    );
                  }}
                >
                  {tr("Add to calendar")}
                </Button>
              </div>
            </Card>
          );
        })
      )}
    </>
  );
}
