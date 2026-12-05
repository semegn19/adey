export const COVER_COOKIE_NAME = "adey_cover";
const COVER_COOKIE_MAX_AGE_SECONDS = 604_800;
const UNLOCK_TARGET_STORAGE_KEY = "adey:unlock-target";

export function isSafeDashboardPath(path: string | null | undefined): path is string {
  return Boolean(
    path &&
      (path === "/dashboard" || path.startsWith("/dashboard/")) &&
      !path.startsWith("//") &&
      !/[\r\n\\]/u.test(path),
  );
}

export function saveUnlockTarget(path: string | null | undefined): void {
  if (typeof sessionStorage === "undefined") return;
  try {
    if (isSafeDashboardPath(path) && path !== "/dashboard") {
      sessionStorage.setItem(UNLOCK_TARGET_STORAGE_KEY, path);
    } else {
      sessionStorage.removeItem(UNLOCK_TARGET_STORAGE_KEY);
    }
  } catch {
    // Ignore storage failures in restricted browsing modes.
  }
}

export function consumeUnlockTarget(): string {
  if (typeof sessionStorage === "undefined") return "/dashboard";
  try {
    const saved = sessionStorage.getItem(UNLOCK_TARGET_STORAGE_KEY);
    sessionStorage.removeItem(UNLOCK_TARGET_STORAGE_KEY);
    return isSafeDashboardPath(saved) ? saved : "/dashboard";
  } catch {
    return "/dashboard";
  }
}

export function hasCoverCookie(): boolean {
  if (typeof document === "undefined") return false;
  return document.cookie
    .split(";")
    .map((part) => part.trim())
    .some((part) => part === `${COVER_COOKIE_NAME}=1`);
}

export function setCoverCookie(): void {
  if (typeof document === "undefined") return;
  const secure =
    typeof location !== "undefined" && location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${COVER_COOKIE_NAME}=1; Path=/; SameSite=Lax; Max-Age=${COVER_COOKIE_MAX_AGE_SECONDS}${secure}`;
}

export function clearCoverCookie(): void {
  if (typeof document === "undefined") return;
  const secure =
    typeof location !== "undefined" && location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${COVER_COOKIE_NAME}=; Path=/; SameSite=Lax; Max-Age=0${secure}`;
}
