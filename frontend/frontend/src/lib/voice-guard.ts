export type MicStatus = "checking" | "ready" | "off" | "unsupported";

export const DEFAULT_SOS_PHRASE = "marigold";
export const DEFAULT_DURESS_PHRASE = "obsidian";

export interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives?: number;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event?: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort?: () => void;
}

export interface SpeechRecognitionEventLike {
  resultIndex?: number;
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}

export type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

export const SPEECH_LOCALE_MAP: Record<string, string> = {
  en: "en-US",
  am: "am-ET",
  so: "so-SO",
  om: "en-US",
  ti: "am-ET",
};

export function speechCtor(): SpeechRecognitionCtor | undefined {
  if (typeof window === "undefined") return undefined;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}

const ADEY_VARIANTS = [
  "adey",
  "aday",
  "a day",
  "ade",
  "addie",
  "adi",
  "አደይ",
  "አዴይ",
];

function editDistanceAtMostOne(a: string, b: string): boolean {
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  let j = 0;
  let edits = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      i += 1;
      j += 1;
    } else {
      edits += 1;
      if (edits > 1) return false;
      if (a.length > b.length) i += 1;
      else if (b.length > a.length) j += 1;
      else {
        i += 1;
        j += 1;
      }
    }
  }
  return edits + (a.length - i) + (b.length - j) <= 1;
}

export function normalizeVoicePhrase(input: string): string {
  return input
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/gu, " ")
    .trim();
}

export function voicePhraseMatches(heard: string, targetPhrase: string): boolean {
  const target = normalizeVoicePhrase(targetPhrase);
  const text = normalizeVoicePhrase(heard);
  if (!target || !text) return false;
  if (text.includes(target)) return true;
  if (target === "adey") {
    if (ADEY_VARIANTS.some((v) => text.includes(v))) return true;
  }
  const compactTarget = target.replace(/\s+/gu, "");
  const compactText = text.replace(/\s+/gu, "");
  if (compactTarget.length >= 4 && compactText.includes(compactTarget)) return true;
  if (!target.includes(" ") && target.length >= 4) {
    const words = text.split(" ");
    if (words.some((w) => editDistanceAtMostOne(w, target))) return true;
  }
  return false;
}

export function recognitionEventMatches(
  event: SpeechRecognitionEventLike,
  targetPhrase: string,
): { matched: boolean; heard: string } {
  const startIndex = Math.max(0, event.resultIndex ?? 0);
  const primarySegments: string[] = [];
  for (let i = startIndex; i < event.results.length; i += 1) {
    const result = event.results[i];
    if (!result) continue;
    const primary = result[0]?.transcript;
    if (primary) primarySegments.push(primary);
    for (let j = 0; j < result.length; j += 1) {
      const alt = result[j]?.transcript;
      if (alt && voicePhraseMatches(alt, targetPhrase)) {
        return {
          matched: true,
          heard: primarySegments.join(" ").trim() || alt.trim(),
        };
      }
    }
  }
  const heard = primarySegments.join(" ").trim();
  return {
    matched: voicePhraseMatches(heard, targetPhrase),
    heard,
  };
}

export async function verifyWakePhraseAudio(
  audioBlob: Blob,
  phrase: string,
  language: string,
): Promise<{ matched: boolean; transcript: string }> {
  if (!audioBlob || audioBlob.size === 0) {
    return { matched: false, transcript: "" };
  }
  try {
    const form = new FormData();
    const ext = audioBlob.type.includes("ogg")
      ? "ogg"
      : audioBlob.type.includes("mp4")
        ? "mp4"
        : "webm";
    form.append("audio", audioBlob, `wake-clip.${ext}`);
    form.append("phrase", phrase || "Adey");
    form.append("language", language || "en");
    form.append("mic_permission_confirmed", "true");
    const res = await fetch("/api/voice/wake-check", {
      method: "POST",
      body: form,
      credentials: "same-origin",
      cache: "no-store",
    });
    if (!res.ok) return { matched: false, transcript: "" };
    const data = (await res.json()) as { matched?: boolean; transcript?: string };
    return {
      matched: Boolean(data?.matched),
      transcript: typeof data?.transcript === "string" ? data.transcript : "",
    };
  } catch {
    return { matched: false, transcript: "" };
  }
}

export interface WakeAudioSampler {
  flushNow: () => void;
  stop: () => void;
}

export async function startWakeAudioSampler(
  onClip: (blob: Blob) => void,
): Promise<WakeAudioSampler | null> {
  if (
    typeof window === "undefined" ||
    !navigator.mediaDevices?.getUserMedia ||
    typeof MediaRecorder === "undefined"
  ) {
    return null;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    let active = true;
    let recorder: MediaRecorder | null = null;
    let chunks: Blob[] = [];
    let cycleTimer: number | null = null;
    let startedAt = 0;

    const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : "";

    const startCycle = () => {
      if (!active) return;
      chunks = [];
      try {
        recorder = mimeType
          ? new MediaRecorder(stream, { mimeType })
          : new MediaRecorder(stream);
      } catch {
        active = false;
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const current = recorder;
      current.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };
      current.onstop = () => {
        const blob =
          chunks.length > 0
            ? new Blob(chunks, { type: current.mimeType || "audio/webm" })
            : null;
        chunks = [];
        if (active) {
          if (blob && blob.size > 0) onClip(blob);
          startCycle();
        }
      };
      startedAt = Date.now();
      current.start();
      cycleTimer = window.setTimeout(() => {
        if (active && current.state === "recording") {
          try {
            current.stop();
          } catch {}
        }
      }, 2600);
    };

    startCycle();

    return {
      flushNow() {
        if (!active || !recorder || recorder.state !== "recording") return;
        if (Date.now() - startedAt < 350) return;
        if (cycleTimer !== null) {
          window.clearTimeout(cycleTimer);
          cycleTimer = null;
        }
        try {
          recorder.stop();
        } catch {}
      },
      stop() {
        active = false;
        if (cycleTimer !== null) {
          window.clearTimeout(cycleTimer);
          cycleTimer = null;
        }
        if (recorder && recorder.state === "recording") {
          try {
            recorder.stop();
          } catch {}
        }
        recorder = null;
        stream.getTracks().forEach((t) => t.stop());
      },
    };
  } catch {
    return null;
  }
}

export async function checkMicrophoneReady(): Promise<MicStatus> {
  if (typeof window === "undefined" || !speechCtor()) {
    return "unsupported";
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    return "unsupported";
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const tracks = stream.getAudioTracks();
    const liveUnmuted = tracks.some((t) => t.readyState === "live" && t.enabled && !t.muted);
    tracks.forEach((t) => t.stop());
    return liveUnmuted ? "ready" : "off";
  } catch {
    return "off";
  }
}
