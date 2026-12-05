import messages from "./ui-translations.json";
import { copy, languages } from "./prototype-content";
export type Language = (typeof languages)[number]["code"];
const catalog: Record<string, readonly string[]> = messages;
export const localeTag: Record<Language, string> = {
  en: "en-ET",
  am: "am-ET",
  om: "om-ET",
  ti: "ti-ET",
  so: "so-ET",
};

const MONTH_NAMES: Record<"om" | "ti" | "so", readonly string[]> = {
  om: [
    "Amajjii",
    "Guraandhala",
    "Bitootessa",
    "Elba",
    "Caamsaa",
    "Waxabajjii",
    "Adoolessa",
    "Hagayya",
    "Fulbaana",
    "Onkoloolessa",
    "Sadaasa",
    "Muddee",
  ],
  ti: [
    "ጥሪ",
    "ለካቲት",
    "መጋቢት",
    "ሚያዝያ",
    "ግንቦት",
    "ሰነ",
    "ሓምለ",
    "ነሓሰ",
    "መስከረም",
    "ጥቅምቲ",
    "ሕዳር",
    "ታሕሳስ",
  ],
  so: [
    "Jannaayo",
    "Febraayo",
    "Maarso",
    "Abriil",
    "Maayo",
    "Juun",
    "Luulyo",
    "Ogosto",
    "Sebtembar",
    "Oktoobar",
    "Nofembar",
    "Disembar",
  ],
};

const WEEKDAY_NAMES: Record<"om" | "ti" | "so", readonly string[]> = {
  om: ["Dilbata", "Wiixata", "Kibxata", "Roobii", "Khamisa", "Jimaata", "Sanbata"],
  ti: ["ሰንበት", "ሰኑይ", "ሰሉስ", "ረቡዕ", "ሓሙስ", "ዓርቢ", "ቀዳም"],
  so: ["Axad", "Isniin", "Talaado", "Arbaco", "Khamiis", "Jimco", "Sabti"],
};

export function formatMonthYear(date: Date, language: Language): string {
  if (language === "om" || language === "ti" || language === "so") {
    return `${MONTH_NAMES[language][date.getMonth()]} ${date.getFullYear()}`;
  }
  return date.toLocaleDateString(localeTag[language], {
    month: "long",
    year: "numeric",
  });
}

export function formatFullDate(date: Date, language: Language): string {
  if (language === "om" || language === "ti" || language === "so") {
    const weekday = WEEKDAY_NAMES[language][date.getDay()];
    const month = MONTH_NAMES[language][date.getMonth()];
    return `${weekday}, ${month} ${date.getDate()}, ${date.getFullYear()}`;
  }
  return date.toLocaleDateString(localeTag[language], { dateStyle: "full" });
}

export function hasKnownLabel(code: string): boolean {
  return Object.prototype.hasOwnProperty.call(labels, code);
}
export function languageOf(value: unknown): Language {
  return languages.some((l) => l.code === value) ? (value as Language) : "en";
}
export function translate(text: string, language: Language): string {
  if (language === "en") return text;
  const index = languages.findIndex((l) => l.code === language);
  return catalog[text]?.[index - 1] ?? text;
}
export function prototypeText(key: string, language: Language) {
  const index = languages.findIndex((l) => l.code === language);
  return translate(copy[key]?.[index] || copy[key]?.[0] || key, language);
}

const labels: Record<string, string> = {
  button: "Button",
  voice: "Voice",
  shake: "Shake",
  physical: "Physical",
  sexual: "Sexual",
  other: "Other",
  category: "Category",
  person: "Person",
  hospital: "Hospital",
  clinic: "Clinic",
  declined: "Declined",
  police: "Police",
  "one-stop": "One-stop center",
  relationship: "Relationship",
  online: "Online",
  workplace: "Workplace",
  requested: "Requested",
  accepted: "Accepted",
  blocked: "Blocked",
  active: "Active",
  matched: "Matched",
  ended: "Ended",
  expired: "Expired",
  invited: "Invited",
  sharing: "Sharing",
  stopped: "Stopped",
  received: "Received",
  acknowledged: "Acknowledged",
  referral_offered: "Referral offered",
  referral_accepted: "Referral accepted",
  referral_declined: "Referral declined",
  pending: "Pending",
  published: "Published",
  rejected: "Rejected",
  correction: "Correction",
  service: "Service feedback",
  hidden: "Hidden",
  dismissed: "Dismissed",
  community: "Community",
  article: "Article",
  video: "Video link",
  menu: "Menu",
  resources: "Resources",
  exit: "Exit",
  health: "Health",
  protection: "Protection",
  legal: "Legal",
  idle: "Stopped",
  sos: "SOS",
  duress: "Duress practice",
  emotional: "Psychosocial",
  support: "Support",
  financial: "Financial wellbeing",
  digital: "Digital safety",
  relationships: "Relationship",
  evidence: "Incident diary",
  all: "All",
  emergency_contact: "Helplines & emergency contacts",
  one_stop_centre: "One-stop center",
  psychosocial: "Psychosocial support",
  helpline: "Helpline",
  humanitarian: "Humanitarian support",
  economic: "Economic support",
  educational: "Educational articles",
  breathing: "Breathing",
  grounding: "Grounding",
  affirmation: "Affirmation",
  wellness_guide: "Wellness guide",
  never: "Never",
  sometimes: "Sometimes",
  often: "Often",
  harassment: "Harassment",
  doxxing_pii: "Exposed personal info",
  harmful_advice: "Harmful advice",
  self_harm_crisis: "Self-harm or crisis",
  spam: "Spam",
  open_registered: "Open to registered members",
  approval_required: "Host approval required",
  invite_only: "Invite only",
  registered: "Registered",
  pending_request: "Pending request",
  sms: "SMS",
  in_app: "In-app",
  confirmed: "Confirmed",
  revoked: "Revoked",
  triggered: "Triggered",
  cancelled: "Cancelled",
  false_alarm: "False alarm",
  resolved: "Resolved",
  escalated: "Escalated",
  threats: "Threats",
  stalking: "Stalking",
  trusted_contact: "Trusted contact",
  walking_buddy: "Walking buddy",
  proposed: "Proposed",
  simulated_logged: "Simulated (logged)",
  sent: "Sent",
  delivered: "Delivered",
  failed: "Failed",
  no_confirmed_contacts: "No confirmed contacts",
  consent_required: "Please grant required consent before continuing.",
  invalid_duress_pin: "Duress PIN did not match or is invalid.",
  invalid_confirmation_code: "Confirmation code did not match.",
  fayda_eligibility_required:
    "Restricted safety features require Fayda-verified eligibility.",
  restricted_feature_requires_verification:
    "Fayda verification is required for this feature.",
  safety_pledge_required: "Please accept the community safety pledge first.",
  trusted_contact_required: "At least one confirmed trusted contact is required.",
  try_later: "Too many requests. Please wait a moment and try again.",
  forbidden: "You do not have permission for this action.",
  not_found: "Requested item was not found.",
  invalid_request: "Please check your inputs and try again.",
  in_review: "In review",
  approved: "Approved",
  verified: "Verified",
  pending_review: "Pending review",
  needs_correction: "Needs correction",
  unpublished: "Unpublished",
  submitted: "Submitted",
  in_progress: "In progress",
  closed: "Closed",
  professional: "Professional",
  organization: "Organization",
  legal_aid: "Legal aid",
  health_facility: "Health facility",
  shelter: "Shelter",
  ngo: "NGO",
  police_unit: "Police unit",
  org_admin: "Organization admin",
  staff: "Staff",
  registration_certificate: "Registration certificate",
  authorization_letter: "Authorization letter",
  credential: "Credential",
  license: "License",
  warn: "Warned",
  hide_content: "Hidden",
  no_action: "Dismissed",
  suspend_7d: "Suspended 7 days",
  ban: "Banned",
  fayda_demo_disabled: "Prototype Fayda toggle is disabled in production.",
  video_link: "Video link",
  guide: "Guide",
  blog: "Blog",
  medical: "Medical",
  psychological: "Psychological",
  therapist: "Therapist",
  all_round: "All-round",
  financial_advisor: "Financial advisor",
  relationship_advisor: "Relationship advisor",
  children_specialist: "Children specialist",
  tfgbv_advisor: "TFGBV advisor",
  shelter_housing: "Shelter & housing",
  social_work: "Social work",
  user_to_professional: "Consultation chat",
  user_to_organization: "Support request chat",
  simulated_helpline: "24h helpline",
  designated_helpline: "Designated 24h helpline",
  nearby_user: "Nearby responder",
  checking_safely: "Checking safely",
  calling_helpline: "Calling helpline",
  within_250m: "Within 250 m",
  within_500m: "Within 500 m",
  "500m_to_1km": "500 m – 1 km",
  "1km_to_2km": "1 – 2 km",
  "2km_to_3km": "2 – 3 km",
  delivery_attempted: "Delivery attempted",
  created: "Created",
  case_coordination: "Case coordination",
  protection_orders: "Protection orders",
  family_law: "Family law",
  rights_counseling: "Rights counseling",
  child_support: "Child & mother support",
  urgent_pep: "Urgent PEP & clinical care",
  documentation: "Medical documentation",
  tfgbv_support: "Online harassment & TFGBV",
  digital_safety: "Digital device safety",
  safety_escort: "Safety escort",
  wheelchair: "Wheelchair accessible",
  "24_7_intake": "24/7 intake",
  private_room: "Private room",
  free_service: "Free service",
  amharic_afaan_oromo: "Amharic & Afaan Oromo",
  children_welcomed: "Children welcomed",
  confidential_location: "Confidential location",
  female_clinicians: "Female clinicians",
  remote_chat: "Remote chat support",
  multilingual: "Multilingual staff",
  youth_friendly: "Youth friendly",
  female_officers: "Female officers",
  tigrinya_support: "Tigrinya support",
  sign_language_interpreter: "Sign language interpreter",
  childcare: "Childcare support",
  legal_counsel: "Legal counsel",
  medical_supplies: "Medical supplies",
  shelter_bed: "Emergency shelter space",
  no_ramp: "No wheelchair ramp",
  no_private_room: "Limited privacy",
  limited_hours: "Limited opening hours",
  language_barrier: "Language barrier",
  body: "My body",
  mind: "My wellbeing",
  life: "Everyday life",
  physical_violence: "Physical violence",
  sexual_violence: "Sexual violence",
  emotional_abuse: "Emotional or psychological abuse",
  economic_abuse: "Economic or financial abuse",
  digital_tfgbv: "Digital abuse (TFGBV)",
  harmful_practices: "Harmful practices",
  medical_support: "Medical & emergency care",
  safe_shelter: "Safe shelter",
  unspecified: "Unspecified",
  en: "English",
  am: "Amharic",
  om: "Afaan Oromoo",
  ti: "Tigrigna",
  so: "Somali",
  low: "Low concern band",
  moderate: "Moderate concern band",
  elevated: "Elevated concern band",
  high: "High concern band",
  skipped: "Skip / N/A",
  respect_emotional: "Respect & emotional safety",
  autonomy: "Autonomy & connection",
  bodily_autonomy: "Bodily & health autonomy",
  physical_safety: "Physical safety",
  support_network: "Support network",
  reauth_required: "Current password is incorrect or required.",
  invalid_reset_token: "Recovery code is invalid or expired.",
};
export function uiLabel(value: string, language: Language) {
  const english = labels[value] || value;
  const original = Object.values(copy).find((v) => v[0] === english);
  return (
    original?.[languages.findIndex((l) => l.code === language)] ||
    translate(english, language)
  );
}
/** Only call for server-owned demo text; never translate user-authored content. */
export function demoText(text: string, language: Language): string {
  const sos = text.match(
    /^SOS practice: (\d+) saved contact\(s\); emergency services and nearby delivery are not connected\. No message sent\.$/,
  );
  if (sos)
    return translate(
      "SOS practice: {count} saved contact(s); emergency services and nearby delivery are not connected. No message sent.",
      language,
    ).replace("{count}", sos[1]);
  const intro = "Here are reading options from the prototype library: ";
  const ending =
    ". Open Guidelines to read the original sources. This is a keyword-based guide, not a clinician, lawyer, or emergency service.";
  const newIntro = "These guides may help: ";
  const newEnding = ". Explore Guidelines for more information.";
  const matchedIntro = text.startsWith(newIntro) ? newIntro : intro;
  const matchedEnding = matchedIntro === newIntro ? newEnding : ending;
  if (text.startsWith(matchedIntro) && text.endsWith(matchedEnding)) {
    const topics = text
      .slice(matchedIntro.length, -matchedEnding.length)
      .split(", ")
      .map((topic) => uiLabel(topic, language))
      .join(", ");
    return translate(newIntro + "{topics}" + newEnding, language).replace(
      "{topics}",
      topics,
    );
  }
  if (text === "I can help you explore wellbeing, relationships, legal support, and online safety. Choose a topic or open Support. This is a guided demo, not a live AI or crisis service.") {
    return translate("Explore wellbeing, relationships, legal support, or online safety. Choose a topic to find guidance, or open Support to see support options.", language);
  }
  return translate(text, language);
}
export function canonicalTopic(text: string) {
  const topics = [
    "Health and wellbeing",
    "Relationships and boundaries",
    "Legal support",
    "Online safety",
  ];
  return (
    topics.find((topic) => text === topic || catalog[topic]?.includes(text)) ||
    text
  );
}
