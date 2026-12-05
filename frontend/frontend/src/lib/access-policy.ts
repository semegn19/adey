/**
 * Shared route policy distinguishing guest-accessible public sections (FR-001)
 * from registered-only safety, community-write, and role-gated sections.
 */

export const GUEST_ALLOWED_SECTIONS = new Set([
  "",
  "home",
  "guidelines",
  "guide",
  "reading",
  "saved",
  "assessment",
  "ask",
  "support",
  "buddy",
  "report",
  "consultation",
  "circles",
  "circle",
  "gatherings",
  "voice",
  "sms",
  "languages",
  "permissions",
]);

export function dashboardSection(pathname: string): string {
  const parts = pathname.split("/").filter(Boolean);
  if (parts[0] !== "dashboard") return "";
  return parts[1] ?? "";
}

export function isGuestAllowedPath(pathname: string): boolean {
  if (pathname === "/dashboard" || pathname === "/dashboard/") return true;
  if (!pathname.startsWith("/dashboard/")) return false;
  return GUEST_ALLOWED_SECTIONS.has(dashboardSection(pathname));
}
