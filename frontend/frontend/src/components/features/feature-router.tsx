"use client";
import { useUiTranslation } from "@/context/LocaleContext";
import { usePathname } from "next/navigation";
import {
  HomeFeature,
  GuidesFeature,
  AssessmentFeature,
} from "./home-and-guides";
import {
  GatheringsFeature,
} from "./community";
import { PartnerFeature } from "./support";
import { ProfessionalWorkspace } from "./professional-workspace";
import { EmergencyFeature } from "./emergency";
import { MySpaceFeature } from "./my-space";
import {
  AssistantFeature,
  SmsFeature,
  VoiceFeature,
} from "./assistant-and-access";
import { PartnerTools } from "./partner-tools";
import { ConnectedCommunity, ConnectedMessages } from "@/components/connected/community";
import { ConnectedSupport } from "@/components/connected/support";
import { Empty, Go } from "./shared";
export function FeatureRouter() {
  const tr = useUiTranslation();
  const segments = usePathname().split("/").slice(2),
    page = segments[0] || "home",
    id = segments[1] ? decodeURIComponent(segments[1]) : undefined;
  if (page === "home") return <HomeFeature />;
  if (["circles", "circle", "new-post", "new-circle", "posts", "member"].includes(page))
    return <ConnectedCommunity key={`${page}/${id ?? ""}`} page={page} id={id} />;
  if (page === "messages" || page === "conversation")
    return <ConnectedMessages key={id ?? page} id={id} />;
  if (page === "gatherings") return <GatheringsFeature />;
  if (["support", "family", "buddy", "report", "consultation"].includes(page))
    return <ConnectedSupport key={`${page}/${id ?? ""}`} page={page} id={id} />;
  if (["emergency", "duress", "helplines", "incidents"].includes(page))
    return <EmergencyFeature key={page} page={page} />;
  if (["guidelines", "guide", "reading", "saved"].includes(page))
    return <GuidesFeature key={page + id} page={page} id={id} />;
  if (page === "assessment") return <AssessmentFeature />;
  if (page === "ask") return <AssistantFeature />;
  if (page === "voice") return <VoiceFeature />;
  if (page === "sms") return <SmsFeature />;
  if (page === "partner") return <PartnerFeature />;
  if (page === "professional") return <ProfessionalWorkspace />;
  if (["studio", "moderation", "insights"].includes(page))
    return <PartnerTools key={page} page={page} />;
  if (
    [
      "space",
      "languages",
      "permissions",
      "contacts",
      "notifications",
      "sos-settings",
      "verification",
    ].includes(page)
  )
    return <MySpaceFeature key={page} page={page} />;
  return (
    <Empty>
      {tr("This page isn’t available.")}
      <Go page="home">{tr("Return home")}</Go>
    </Empty>
  );
}
