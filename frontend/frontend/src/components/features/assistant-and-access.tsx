"use client";
import { useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { localeTag } from "@/lib/i18n";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiClient } from "@/lib/api-client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Card } from "@/components/ui/card";
import { AdeyChatIcon } from "@/components/ui/adey-chat-icon";
import { Icon } from "@/components/ui/icon";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { useFeatures } from "./feature-provider";
import {
  Act,
  Go,
  Notice,
  Title,
  route,
} from "./shared";
import type {
  RagCitation,
  RagConversationSummary,
  RagCrisisAlert,
  RagRecommendedAction,
  SupportedLanguage,
} from "@/types/phase2";

type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult:
    | ((e: {
        results: {
          [index: number]: { [index: number]: { transcript: string } };
        };
      }) => void)
    | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  abort: () => void;
};

interface ChatBubble {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: RagCitation[];
  warnings: string[];
  crisisAlert?: RagCrisisAlert;
  recommendedActions?: RagRecommendedAction[];
  disclaimer?: string;
  audioDataUrl?: string | null;
}

function voiceFilenameForMime(mimeType: string): string {
  const clean = mimeType.toLowerCase();
  if (clean.includes("mp4") || clean.includes("m4a")) return "voice.mp4";
  if (clean.includes("ogg")) return "voice.ogg";
  if (clean.includes("wav")) return "voice.wav";
  if (clean.includes("mpeg") || clean.includes("mp3")) return "voice.mp3";
  return "voice.webm";
}

function actionRoute(action: RagRecommendedAction): string {
  if (action.action_type === "sos") return "emergency";
  if (action.action_type === "directory") return "support";
  if (action.action_type === "resource") return "guidelines";
  if (action.action_type === "self_care") return "home";
  return "support";
}

export function AssistantFeature() {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { user } = useAuth();
  const { askDraft, setAskDraft } = useFeatures();
  const [draft, setDraft] = useState(() => askDraft);
  useEffect(() => {
    if (!askDraft) return;
    queueMicrotask(() => {
      setDraft(askDraft);
      setAskDraft("");
    });
  }, [askDraft, setAskDraft]);
  const [messages, setMessages] = useState<ChatBubble[]>([]);
  const [conversations, setConversations] = useState<RagConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [saveHistory, setSaveHistory] = useState(false);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [recording, setRecording] = useState(false);
  const [playingAudioId, setPlayingAudioId] = useState<string | null>(null);
  const [loadingAudioId, setLoadingAudioId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const log = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const submitting = useRef(false);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const discardRecordingRef = useRef(false);
  const audioPlayerRef = useRef<HTMLAudioElement | null>(null);

  const stopAudioPlayback = useCallback(() => {
    const player = audioPlayerRef.current;
    if (player) {
      player.pause();
      player.src = "";
      audioPlayerRef.current = null;
    }
    if (typeof window !== "undefined") {
      window.speechSynthesis?.cancel();
    }
    setPlayingAudioId(null);
  }, []);

  const stopMicTracks = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  const stopAllVoiceActivity = useCallback(() => {
    stopAudioPlayback();
    const rec = recorderRef.current;
    if (rec && rec.state === "recording") {
      discardRecordingRef.current = true;
      rec.stop();
    } else {
      stopMicTracks();
      setRecording(false);
    }
  }, [stopAudioPlayback, stopMicTracks]);

  const playAudioReply = useCallback(
    (bubbleId: string, dataUrl: string) => {
      if (playingAudioId === bubbleId) {
        stopAudioPlayback();
        return;
      }
      stopAudioPlayback();
      const audio = new Audio(dataUrl);
      audioPlayerRef.current = audio;
      setPlayingAudioId(bubbleId);
      audio.onended = () => {
        if (audioPlayerRef.current === audio) {
          audioPlayerRef.current = null;
          setPlayingAudioId(null);
        }
      };
      audio.onerror = () => {
        if (audioPlayerRef.current === audio) {
          audioPlayerRef.current = null;
          setPlayingAudioId(null);
        }
      };
      void audio.play().catch(() => {
        if (audioPlayerRef.current === audio) {
          audioPlayerRef.current = null;
          setPlayingAudioId(null);
        }
      });
    },
    [playingAudioId, stopAudioPlayback],
  );

  const handleListenClick = useCallback(
    async (bubble: ChatBubble) => {
      if (playingAudioId === bubble.id) {
        stopAudioPlayback();
        return;
      }
      if (bubble.audioDataUrl) {
        playAudioReply(bubble.id, bubble.audioDataUrl);
        return;
      }
      if (loadingAudioId === bubble.id) return;
      stopAudioPlayback();
      setLoadingAudioId(bubble.id);
      try {
        const res = await apiClient.ask.tts({
          text: bubble.content,
          lang: language as SupportedLanguage,
        });
        if (res.audio_tts_available && res.audio_base64 && res.audio_mime) {
          const dataUrl = `data:${res.audio_mime};base64,${res.audio_base64}`;
          setMessages((prev) =>
            prev.map((m) => (m.id === bubble.id ? { ...m, audioDataUrl: dataUrl } : m)),
          );
          playAudioReply(bubble.id, dataUrl);
          return;
        }
      } catch {
        // Fall through to browser speechSynthesis fallback
      } finally {
        setLoadingAudioId((prev) => (prev === bubble.id ? null : prev));
      }

      if (typeof window !== "undefined" && window.speechSynthesis) {
        const utter = new SpeechSynthesisUtterance(bubble.content);
        utter.lang = localeTag[language];
        setPlayingAudioId(bubble.id);
        utter.onend = () => setPlayingAudioId((prev) => (prev === bubble.id ? null : prev));
        utter.onerror = () => setPlayingAudioId((prev) => (prev === bubble.id ? null : prev));
        window.speechSynthesis.speak(utter);
        return;
      }
      setError("Audio playback is unavailable for this message.");
    },
    [language, loadingAudioId, playAudioReply, playingAudioId, stopAudioPlayback],
  );

  useEffect(() => {
    const onHidden = () => {
      if (document.hidden) stopAllVoiceActivity();
    };
    window.addEventListener("adey:stop-device", stopAllVoiceActivity);
    document.addEventListener("visibilitychange", onHidden);
    return () => {
      window.removeEventListener("adey:stop-device", stopAllVoiceActivity);
      document.removeEventListener("visibilitychange", onHidden);
      stopAllVoiceActivity();
    };
  }, [stopAllVoiceActivity]);

  const loadHistory = useCallback(async (targetId?: string, fresh = false) => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.ask.list(
        targetId ? { conversationId: targetId } : fresh ? { fresh: true } : {},
      );
      setConversations(res.conversations);
      if (fresh) {
        setConversationId(null);
        setMessages([]);
      } else if (res.activeConversation) {
        setConversationId(res.activeConversation.id);
        setMessages(
          res.activeConversation.messages.map((m) => ({
            id: m.id,
            role: m.role,
            content: m.content,
            citations: m.citations,
            warnings: m.warnings,
          })),
        );
      } else {
        setConversationId(null);
        setMessages([]);
      }
    } catch {
      setError("Assistant history could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!user?.id) return;
    let cancelled = false;
    queueMicrotask(() => {
      if (!cancelled) void loadHistory();
    });
    return () => {
      cancelled = true;
    };
  }, [user?.id, loadHistory]);

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [messages.length, sending]);

  async function send() {
    const message = draft.trim();
    if (!message || sending || submitting.current) return;
    submitting.current = true;
    setSending(true);
    setError(null);
    const tempId = `pending-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: tempId, role: "user", content: message, citations: [], warnings: [] },
    ]);
    setDraft("");
    try {
      const res = await apiClient.ask.chat({
        message,
        conversation_id: conversationId,
        lang: language as SupportedLanguage,
        save_history: saveHistory,
      });
      if (res.conversation_id) {
        setConversationId(res.conversation_id);
      }
      setMessages((prev) => [
        ...prev,
        {
          id: `reply-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          citations: res.citations,
          warnings: res.warnings,
          crisisAlert: res.crisis_alert,
          recommendedActions: res.recommended_actions,
          disclaimer: res.disclaimer,
        },
      ]);
      if (res.history_saved) {
        const listRes = await apiClient.ask.list({
          conversationId: res.conversation_id ?? undefined,
        });
        setConversations(listRes.conversations);
      }
    } catch {
      setError("We couldn’t reach the support assistant right now.");
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      setDraft(message);
    } finally {
      submitting.current = false;
      setSending(false);
    }
  }

  async function sendVoiceBlob(blob: Blob, mimeType: string) {
    if (!blob.size || sending || submitting.current) return;
    submitting.current = true;
    setSending(true);
    setError(null);
    try {
      const res = await apiClient.ask.voice({
        audio: blob,
        filename: voiceFilenameForMime(mimeType),
        conversation_id: conversationId,
        lang: language as SupportedLanguage,
        save_history: saveHistory,
        mic_permission_confirmed: true,
        include_audio: true,
      });
      if (res.conversation_id) {
        setConversationId(res.conversation_id);
      }
      const audioDataUrl =
        res.audio_tts_available && res.audio_base64 && res.audio_mime
          ? `data:${res.audio_mime};base64,${res.audio_base64}`
          : null;
      const replyId = `voice-reply-${Date.now()}`;
      setMessages((prev) => [
        ...prev,
        ...(res.transcription_ok && res.transcript.trim()
          ? [
              {
                id: `voice-user-${Date.now()}`,
                role: "user" as const,
                content: res.transcript.trim(),
                citations: [],
                warnings: [],
              },
            ]
          : []),
        {
          id: replyId,
          role: "assistant",
          content: res.reply,
          citations: res.citations,
          warnings: res.warnings,
          crisisAlert: res.crisis_alert,
          recommendedActions: res.recommended_actions,
          disclaimer: res.disclaimer,
          audioDataUrl,
        },
      ]);
      if (audioDataUrl) {
        playAudioReply(replyId, audioDataUrl);
      }
      if (res.history_saved) {
        const listRes = await apiClient.ask.list({
          conversationId: res.conversation_id ?? undefined,
        });
        setConversations(listRes.conversations);
      }
    } catch {
      setError("We couldn’t process your voice question right now. You can try again or type below.");
    } finally {
      submitting.current = false;
      setSending(false);
    }
  }

  async function toggleVoiceRecording() {
    if (sending) return;
    const activeRecorder = recorderRef.current;
    if (activeRecorder && activeRecorder.state === "recording") {
      discardRecordingRef.current = false;
      activeRecorder.stop();
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Voice recording is unavailable in this browser. You can type your question below.");
      return;
    }
    stopAudioPlayback();
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const rec = new MediaRecorder(stream);
      recorderRef.current = rec;
      discardRecordingRef.current = false;
      const chunks: Blob[] = [];
      rec.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data);
      };
      rec.onstop = () => {
        stopMicTracks();
        recorderRef.current = null;
        setRecording(false);
        if (discardRecordingRef.current) {
          discardRecordingRef.current = false;
          return;
        }
        const mimeType = rec.mimeType || chunks[0]?.type || "audio/webm";
        const recorded = new Blob(chunks, { type: mimeType });
        if (recorded.size > 0) {
          void sendVoiceBlob(recorded, mimeType);
        }
      };
      rec.start();
      setRecording(true);
    } catch {
      stopMicTracks();
      setRecording(false);
      setError("Microphone permission was denied or is unavailable. You can type your question below.");
    }
  }

  async function clearChat() {
    setError(null);
    try {
      await apiClient.ask.clear(conversationId ?? undefined);
      setConversationId(null);
      setMessages([]);
      const listRes = await apiClient.ask.list({ fresh: true });
      setConversations(listRes.conversations);
    } catch {
      setError("Conversation could not be cleared.");
    }
  }

  const topics = [
    { label: tr("Health and wellbeing"), icon: "heart" },
    { label: tr("Relationships and boundaries"), icon: "people" },
    { label: tr("Legal support"), icon: "book" },
    { label: tr("Online safety"), icon: "lock" },
  ] as const;

  return (
    <section className="adey-chat">
      <header className="adey-chat-heading">
        <span className="adey-chat-avatar">
          <AdeyChatIcon width="36" height="36" />
        </span>
        <Title
          title={tr("Ask Adey")}
          description={tr("Explore guidance grounded in verified Ethiopian resources.")}
        />
      </header>
      <div className="assistant-panel">
        <div className="adey-chat-toolbar">
          <span>{tr("Guidance from our audited knowledge base")}</span>
          <div className="action-row">
            {conversations.length > 0 && (
              <Button
                variant="quiet"
                disabled={sending}
                onClick={() => void loadHistory(undefined, true)}
              >
                {tr("New conversation")}
              </Button>
            )}
            <Button
              variant="quiet"
              disabled={sending || (!messages.length && !conversationId)}
              onClick={() => void clearChat()}
            >
              {tr("Clear conversation")}
            </Button>
          </div>
        </div>
        {conversations.length > 1 && (
          <div className="action-row">
            {conversations.slice(0, 4).map((c) => (
              <Button
                key={c.id}
                variant={c.id === conversationId ? "primary" : "quiet"}
                onClick={() => void loadHistory(c.id)}
              >
                {c.title.slice(0, 32)}
              </Button>
            ))}
          </div>
        )}
        {error && <Alert>{tr(error)}</Alert>}
        <div
          className="conversation-log"
          role="log"
          ref={log}
          aria-label={tr("Conversation with Adey")}
          aria-live="polite"
          aria-relevant="additions"
        >
          {loading && !messages.length ? (
            <Skeleton label={tr("Loading your space…")} />
          ) : !messages.length ? (
            <div className="assistant-welcome">
              <h2>{tr("What’s on your mind?")}</h2>
              <p>{tr("Choose a topic or write your own question.")}</p>
              <div className="adey-chat-topics">
                {topics.map((topic) => (
                  <button
                    type="button"
                    key={topic.label}
                    disabled={sending}
                    onClick={() => {
                      setDraft(topic.label);
                      input.current?.focus();
                    }}
                  >
                    <Icon name={topic.icon} />
                    <span>{topic.label}</span>
                    <Icon name="arrow" />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                className={`chat-message ${m.role === "user" ? "chat-you" : ""}`}
                key={m.id}
              >
                <small>{m.role === "user" ? tr("You") : tr("Adey")}</small>
                {m.crisisAlert && m.crisisAlert.level !== "none" && m.crisisAlert.banner && (
                  <Alert>
                    <div>
                      <strong>{m.crisisAlert.banner}</strong>
                      {m.crisisAlert.helplines.map((h, i) =>
                        h.phone ? (
                          <div key={i}>
                            <a
                              className="feature-link"
                              href={`tel:${h.phone.replace(/[^\d+]/gu, "")}`}
                            >
                              {tr(h.label)}: {h.phone}
                            </a>
                          </div>
                        ) : null,
                      )}
                    </div>
                  </Alert>
                )}
                {m.content.split(/\n{2,}/u).map((para, idx) => (
                  <p key={idx}>{para}</p>
                ))}
                {m.warnings.map((w, idx) => (
                  <p key={idx} className="field-hint">
                    {w}
                  </p>
                ))}
                {m.citations.length > 0 && (
                  <div className="field-hint">
                    <strong>{tr("Sources")}:</strong>{" "}
                    {m.citations.map((c, idx) => (
                      <span key={c.chunk_id}>
                        {idx > 0 ? " · " : ""}
                        {c.source_url && c.source_url.startsWith("https://") ? (
                          <a
                            className="feature-link"
                            href={c.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            {c.title}
                          </a>
                        ) : (
                          c.title
                        )}
                      </span>
                    ))}
                  </div>
                )}
                {m.recommendedActions && m.recommendedActions.length > 0 && (
                  <div className="action-row">
                    {m.recommendedActions.map((actItem, idx) =>
                      actItem.action_type === "helpline" && actItem.phone ? (
                        <a
                          key={idx}
                          className="feature-link"
                          href={`tel:${actItem.phone.replace(/[^\d+]/gu, "")}`}
                        >
                          {tr(actItem.label)} ({actItem.phone})
                        </a>
                      ) : (
                        <Go key={idx} page={actionRoute(actItem)}>
                          {tr(actItem.label)}
                        </Go>
                      ),
                    )}
                  </div>
                )}
                {m.disclaimer && <p className="field-hint">{m.disclaimer}</p>}
                {m.role === "assistant" && (
                  <div className="action-row">
                    <Button
                      type="button"
                      variant="quiet"
                      disabled={loadingAudioId === m.id}
                      onClick={() => void handleListenClick(m)}
                    >
                      <Icon
                        name={playingAudioId === m.id ? "stop" : "volume"}
                        width="16"
                        height="16"
                      />
                      {loadingAudioId === m.id
                        ? tr("Loading audio…")
                        : playingAudioId === m.id
                          ? tr("Stop audio")
                          : tr("Listen")}
                    </Button>
                  </div>
                )}
              </div>
            ))
          )}
          {sending && (
            <p className="adey-chat-pending" role="status">
              {tr("Finding guidance…")}
            </p>
          )}
        </div>
        <form
          className="adey-chat-composer"
          onSubmit={(event) => {
            event.preventDefault();
            void send();
          }}
        >
          <label htmlFor="adey-question">{tr("Your question")}</label>
          {recording && (
            <p className="adey-chat-recording-note" role="status">
              {tr("Recording voice question… tap Stop to send.")}
            </p>
          )}
          <div className="adey-chat-input-row">
            <textarea
              ref={input}
              id="adey-question"
              name="message"
              rows={2}
              value={draft}
              maxLength={2000}
              required
              disabled={sending || recording}
              placeholder={tr("Write your question…")}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (
                  event.key === "Enter" &&
                  !event.shiftKey &&
                  !event.nativeEvent.isComposing &&
                  window.matchMedia("(pointer: fine)").matches
                ) {
                  event.preventDefault();
                  void send();
                }
              }}
            />
            <Button
              type="button"
              variant={recording ? "primary" : "secondary"}
              className={`adey-chat-voice ${recording ? "is-recording" : ""}`}
              disabled={sending}
              aria-pressed={recording}
              aria-label={recording ? tr("Stop and send voice question") : tr("Ask with voice")}
              title={recording ? tr("Stop and send voice question") : tr("Ask with voice")}
              onClick={() => void toggleVoiceRecording()}
            >
              <Icon name={recording ? "stop" : "mic"} width="20" height="20" />
            </Button>
            <Button
              type="submit"
              className="adey-chat-send"
              loading={sending}
              disabled={sending || recording || !draft.trim()}
              aria-label={tr("Send question")}
              title={tr("Send question")}
            >
              {!sending && <Icon name="arrow" width="22" height="22" />}
            </Button>
          </div>
          <label className="check-label">
            <input
              type="checkbox"
              checked={saveHistory}
              onChange={(e) => setSaveHistory(e.target.checked)}
            />
            {tr("Save encrypted conversation history temporarily")}
          </label>
          <div className="adey-chat-composer-footer">
            <Go page="voice">{tr("Voice tools")}</Go>
            <Go page="support">{tr("Find support")}</Go>
            <Go page="guidelines">{tr("Explore guides")}</Go>
          </div>
        </form>
      </div>
    </section>
  );
}
export function VoiceFeature() {
  const tr = useUiTranslation();
  const { data, setAskDraft } = useFeatures(),
    router = useRouter();
  const [text, setText] = useState(""),
    [status, setStatus] = useState(""),
    [listening, setListening] = useState(false),
    [interpreting, setInterpreting] = useState(false);
  const recognition = useRef<Recognition | null>(null),
    generation = useRef(0);
  function stop() {
    generation.current++;
    recognition.current?.abort();
    recognition.current = null;
    window.speechSynthesis?.cancel();
    setListening(false);
  }
  useEffect(() => {
    const hidden = () => {
      if (document.hidden) stop();
    };
    window.addEventListener("adey:stop-device", stop);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      window.removeEventListener("adey:stop-device", stop);
      document.removeEventListener("visibilitychange", hidden);
      stop();
    };
  }, []);
  useEffect(() => {
    if (!data?.permissions.speech) queueMicrotask(stop);
  }, [data?.permissions.speech]);
  if (!data) return null;
  const locale = {
    en: "en-ET",
    am: "am-ET",
    om: "om-ET",
    ti: "ti-ET",
    so: "so-SO",
  }[data.language];
  function listen() {
    stop();
    setStatus("");
    const Constructor =
      (
        window as unknown as {
          SpeechRecognition?: new () => Recognition;
          webkitSpeechRecognition?: new () => Recognition;
        }
      ).SpeechRecognition ??
      (window as unknown as { webkitSpeechRecognition?: new () => Recognition })
        .webkitSpeechRecognition;
    if (!Constructor) {
      setStatus(
        tr("Speech input is unavailable in this browser. You can type below."),
      );
      return;
    }
    const epoch = generation.current;
    const r = new Constructor();
    recognition.current = r;
    r.lang = locale;
    r.interimResults = false;
    r.onresult = (e) => {
      if (epoch === generation.current && !document.hidden)
        setText(e.results[0][0].transcript);
    };
    r.onerror = () => {
      if (epoch === generation.current) {
        setListening(false);
        setStatus(
          tr(
            "Speech recognition was denied or is unavailable for this language.",
          ),
        );
      }
    };
    r.onend = () => {
      if (epoch === generation.current) setListening(false);
    };
    try {
      r.start();
      setListening(true);
    } catch {
      setStatus(tr("Could not start speech recognition."));
    }
  }
  function speak() {
    if (!window.speechSynthesis) {
      setStatus(tr("Speech output is not available."));
      return;
    }
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(
      text ||
        tr(
          "Welcome to Adey. You can explore guidelines, community, or support.",
        ),
    );
    utterance.lang = locale;
    speechSynthesis.speak(utterance);
  }
  return (
    <>
      <Title
        title={tr("Voice & accessible access")}
        description={tr(
          "You can always type or use the navigation buttons instead.",
        )}
      />
      <Notice>
        {tr(
          "Browser speech may use an external speech provider. Language availability depends on your device. Do not dictate real sensitive information in this demo.",
        )}
      </Notice>
      {!data.permissions.speech ? (
        <Go page="permissions">{tr("Choose speech consent")}</Go>
      ) : (
        <Card>
          <div className="action-row">
            <Button onClick={() => (listening ? stop() : listen())}>
              {listening ? tr("Stop listening") : tr("Speak to type")}
            </Button>
            <Button variant="secondary" onClick={speak}>
              {tr("Read text aloud")}
            </Button>
            <Button variant="quiet" onClick={stop}>
              {tr("Stop voice")}
            </Button>
          </div>
          <label className="field">
            {tr("Review your text")}
            <textarea
              className="input"
              rows={5}
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={2000}
            />
          </label>
          <div className="action-row">
            <Button
              disabled={!text.trim() || interpreting}
              loading={interpreting}
              onClick={async () => {
                setInterpreting(true);
                try {
                  const res = await apiClient.voice.interpret({
                    transcript: text.trim(),
                    language: data.language,
                    micPermissionConfirmed: true,
                  });
                  setStatus(tr(res.result.spoken_guidance));
                  const intentRoutes: Record<string, string> = {
                    trigger_sos: route("emergency"),
                    quick_exit: "/calendar",
                    open_directory: route("support"),
                    open_resources: route("guidelines"),
                    open_self_care: route("home"),
                    open_diary: route("incidents"),
                  };
                  const target = intentRoutes[res.result.intent];
                  if (target) router.push(target);
                } catch (err) {
                  setStatus(
                    err instanceof ApiError
                      ? tr.label(err.code)
                      : tr("Could not interpret voice command."),
                  );
                } finally {
                  setInterpreting(false);
                }
              }}
            >
              {tr("Interpret voice command & go")}
            </Button>
            <Button
              variant="secondary"
              disabled={!text.trim()}
              onClick={() => {
                setAskDraft(text.trim());
                setText("");
                router.push(route("ask"));
              }}
            >
              {tr("Send reviewed text to Ask Adey")}
            </Button>
          </div>
          <p role="status">{status}</p>
        </Card>
      )}
      <div className="reading-grid">
        <Card interactive className="voice-quick-card">
          <h2>{tr("Guidelines")}</h2>
          <Go overlay page="guidelines">
            {tr("Explore guides")}
          </Go>
        </Card>
        <Card interactive className="voice-quick-card">
          <h2>{tr("Community")}</h2>
          <Go overlay page="circles">
            {tr("Find your circle")}
          </Go>
        </Card>
        <Card interactive className="voice-quick-card">
          <h2>{tr("Support")}</h2>
          <Go overlay page="report">
            {tr("Find support")}
          </Go>
        </Card>
      </div>
    </>
  );
}
export function SmsFeature() {
  const tr = useUiTranslation();
  const { data } = useFeatures();
  if (!data) return null;
  return (
    <>
      <Title
        title={tr("Feature-phone access")}
        description={tr("Rehearse a short SMS / USSD menu.")}
      />
      <Notice>
        {tr(
          "Screen simulation only. There is no telecom gateway, shortcode, SMS delivery, or charge. Real SMS can remain visible on a shared phone.",
        )}
      </Notice>
      <Card className="phone-demo">
        <span className="eyebrow">{tr("ADEY demo menu")}</span>
        <div role="log" aria-label={tr("SMS demo transcript")}>
          {data.sms.map((m, i) => (
            <div key={i}>
              <strong>
                {tr("You:")} {tr.label(m.choice)}
              </strong>
              <p>{tr.demo(m.reply)}</p>
            </div>
          ))}
        </div>
        <div className="phone-keypad">
          {(["menu", "support", "resources", "exit"] as const).map(
            (choice, i) => (
              <Act key={choice} command={{ type: "sms", choice }}>
                {i === 3 ? "0" : i + 1} · {tr.label(choice)}
              </Act>
            ),
          )}
        </div>
      </Card>
    </>
  );
}
