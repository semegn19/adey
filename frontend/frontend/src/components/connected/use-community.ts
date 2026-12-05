"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient, ApiError } from "@/lib/api-client";
import { useAuth } from "@/context/AuthContext";
import type {
  CommunityCommand,
  CommunityQuery,
  CommunitySnapshot,
} from "@/types/community";
import { featureError } from "@/components/features/feature-provider";

export function connectionError(error: unknown) {
  const errors: Record<string, string> = {
    member_unavailable:
      "This person is unavailable. Check the invitation code or return to your conversations.",
    request_not_accepted: "Wait for the other person to accept your request.",
    request_unavailable: "This request has changed. Refresh and try again.",
    post_unavailable: "This post is no longer available.",
    sharing_not_active:
      "Location sharing has ended. Start a new session to share again.",
    location_expired:
      "Your location is out of date. Try again with a fresh location.",
    map_service_unavailable:
      "The map service is unavailable. Please try again shortly.",
    connection_limit: "You can connect with up to 25 trusted people.",
  };
  return error instanceof ApiError && errors[error.code]
    ? errors[error.code]
    : featureError(error);
}

export function useCommunity(query: CommunityQuery = {}) {
  const { user } = useAuth();
  const owner = user?.id;
  const key = JSON.stringify(query);
  const [result, setResult] = useState<{
    key: string;
    owner: string;
    data: CommunitySnapshot;
  } | null>(null);
  const [error, setError] = useState<string | null>(null),
    [busy, setBusy] = useState(false);
  const epoch = useRef(0),
    working = useRef(false),
    controller = useRef<AbortController | null>(null);
  const refresh = useCallback(async () => {
    if (!owner || working.current) return;
    const ticket = ++epoch.current;
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    try {
      const data = await apiClient.community.get(JSON.parse(key), {
        signal: request.signal,
      });
      if (ticket !== epoch.current) return;
      setResult({ key, owner, data });
      setError(null);
    } catch (e) {
      if (ticket !== epoch.current || request.signal.aborted) return;
      setError(connectionError(e));
      // Never leave stale family coordinates on screen after connection loss.
      setResult((previous) =>
        e instanceof ApiError && e.status === 401
          ? null
          : previous && {
              ...previous,
              data: {
                ...previous.data,
                connections: previous.data.connections.map((c) => ({
                  ...c,
                  position: null,
                })),
              },
            },
      );
    }
  }, [key, owner]);
  const invalidate = useCallback(() => {
    ++epoch.current;
    controller.current?.abort();
  }, []);
  useEffect(() => {
    const start = setTimeout(() => void refresh(), 0);
    const timer = setInterval(() => {
      if (!document.hidden) void refresh();
    }, 5000);
    const visible = () => {
      if (!document.hidden) void refresh();
    };
    document.addEventListener("visibilitychange", visible);
    return () => {
      clearTimeout(start);
      clearInterval(timer);
      document.removeEventListener("visibilitychange", visible);
      invalidate();
    };
  }, [refresh, invalidate]);
  const act = useCallback(
    async (command: CommunityCommand) => {
      if (!owner || working.current) return null;
      working.current = true;
      setBusy(true);
      setError(null);
      const ticket = ++epoch.current;
      controller.current?.abort();
      try {
        const next = await apiClient.community.mutate(
          command,
          command.type === "block" ? {} : JSON.parse(key),
        );
        if (ticket !== epoch.current) return null;
        setResult({ key, owner, data: next });
        return next;
      } catch (e) {
        if (ticket === epoch.current) setError(connectionError(e));
        return null;
      } finally {
        working.current = false;
        setBusy(false);
      }
    },
    [key, owner],
  );
  const data =
    result?.key === key && result.owner === owner ? result.data : null;
  return { data, error, busy, refresh, act };
}
