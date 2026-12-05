import { SkipLink } from "@/components/skip-link";
import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import "./workspace.css";
import { AuthProvider } from "../context/AuthContext";
import { Suspense } from "react";
import { BackendWakeupNotice } from "@/components/backend-wakeup-notice";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: "Adey — Simple period & cycle tracking", template: "%s | Adey" },
  description: "Track your periods, daily symptoms, PMS phases, and cycle predictions in one calm calendar.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col"><SkipLink /><AuthProvider>{children}</AuthProvider><Suspense fallback={null}><BackendWakeupNotice /></Suspense></body>
    </html>
  );
}
