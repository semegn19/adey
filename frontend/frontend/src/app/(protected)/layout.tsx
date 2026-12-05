import { io } from "next/cache";
import { previewEnabled } from "@/lib/preview";
import { Suspense, type ReactNode } from "react";
import { cookies, headers } from "next/headers";
import { NextRequest } from "next/server";
import { redirect } from "next/navigation";
import { authenticatedSession } from "@/lib/auth-server";
import { isGuestAllowedPath } from "@/lib/access-policy";
import { ProtectedApp } from "@/components/protected/app-shell";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata = {
  title: "My space | Adey",
  robots: { index: false, follow: false },
};

async function SessionGate({ children }: { children: ReactNode }) {
  await io();
  const jar = await cookies();
  if (jar.get("adey_cover")?.value === "1") redirect("/calendar");
  const hdrs = await headers();
  const pathname = hdrs.get("x-adey-pathname") ?? "/dashboard";
  const guestAllowed = isGuestAllowedPath(pathname);

  const request = new NextRequest("http://localhost/dashboard", {
    headers: { cookie: jar.toString() },
  });
  const current = await authenticatedSession(request);
  if (!current && !guestAllowed) {
    redirect(previewEnabled() ? "/preview" : "/signin");
  }
  if (current?.session.user.isGuest && !guestAllowed) {
    redirect("/signin");
  }
  return <ProtectedApp>{children}</ProtectedApp>;
}

export default function ProtectedLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<Skeleton />}>
      <SessionGate>{children}</SessionGate>
    </Suspense>
  );
}
