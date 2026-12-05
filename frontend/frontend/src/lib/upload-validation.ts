import { AuthError } from "@/lib/auth-server";

export const MAX_AUDIO_UPLOAD_BYTES = 10 * 1024 * 1024;
export const MAX_EVIDENCE_UPLOAD_BYTES = 15 * 1024 * 1024;

function extOf(name: string): string {
  const clean = name.split(/[\\/]/u).pop()?.trim().toLowerCase() ?? "";
  const dot = clean.lastIndexOf(".");
  return dot > 0 ? clean.slice(dot + 1) : "";
}

function startsWithBytes(buf: Uint8Array, prefix: readonly number[]): boolean {
  if (buf.length < prefix.length) return false;
  return prefix.every((b, idx) => buf[idx] === b);
}

function asciiSlice(buf: Uint8Array, start: number, end: number): string {
  if (buf.length < end) return "";
  return String.fromCharCode(...buf.slice(start, end));
}

export async function validateUploadFile(
  file: File,
  kind: "audio" | "evidence",
  maxBytes: number,
): Promise<void> {
  if (file.size === 0 || file.size > maxBytes) {
    throw new AuthError("invalid_request", file.size > maxBytes ? 413 : 400);
  }
  const ext = extOf(file.name);
  const head = new Uint8Array(await file.slice(0, 16).arrayBuffer());

  if (kind === "evidence") {
    const valid =
      (ext === "pdf" && asciiSlice(head, 0, 5) === "%PDF-") ||
      (ext === "png" && startsWithBytes(head, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])) ||
      ((ext === "jpg" || ext === "jpeg") && startsWithBytes(head, [0xff, 0xd8, 0xff]));
    if (!valid) throw new AuthError("unsupported_file_type", 415);
    return;
  }

  const validAudio =
    (ext === "webm" && startsWithBytes(head, [0x1a, 0x45, 0xdf, 0xa3])) ||
    ((ext === "ogg" || ext === "opus") && asciiSlice(head, 0, 4) === "OggS") ||
    (ext === "wav" && asciiSlice(head, 0, 4) === "RIFF" && asciiSlice(head, 8, 12) === "WAVE") ||
    (ext === "mp3" &&
      (asciiSlice(head, 0, 3) === "ID3" ||
        (head.length >= 2 && head[0] === 0xff && (head[1] & 0xe0) === 0xe0))) ||
    ((ext === "m4a" || ext === "mp4") && asciiSlice(head, 4, 8) === "ftyp") ||
    (ext === "aac" &&
      (asciiSlice(head, 0, 3) === "ID3" ||
        (head.length >= 2 && head[0] === 0xff && (head[1] & 0xf0) === 0xf0) ||
        asciiSlice(head, 4, 8) === "ftyp"));
  if (!validAudio) throw new AuthError("unsupported_file_type", 415);
}
