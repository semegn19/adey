export type HelplineCategory =
  | "gbv_legal"
  | "medical_ambulance"
  | "police"
  | "mental_health"
  | "srh";

export interface VerifiedHelpline {
  id: string;
  name: string;
  operator: string;
  phone: string;
  dialHref: string;
  altPhone?: string;
  category: HelplineCategory;
  coverage: "national" | "addis_ababa" | "outside_addis";
  coverageLabel: string;
  tollFree: boolean;
  confidence: "HIGH" | "MEDIUM";
  languages?: string;
  hours?: string;
  description: string;
}

/**
 * Strictly verified operational Ethiopian helplines audited from
 * backend/data/Ethiopia GBV Services Directory.md (Section C, RM-01..RM-11).
 * Excludes closed (6388) and unverified LOW-confidence aggregator lines.
 */
export const VERIFIED_HELPLINES: ReadonlyArray<VerifiedHelpline> = [
  {
    id: "RM-01",
    name: "EWLA National SGBV Legal Aid Hotline",
    operator: "Ethiopian Women Lawyers Association / Ethio Telecom / UNFPA",
    phone: "7711",
    dialHref: "tel:7711",
    altPhone: "+251 11 550 8783",
    category: "gbv_legal",
    coverage: "national",
    coverageLabel: "National",
    tollFree: true,
    confidence: "HIGH",
    languages: "Amharic, Afaan Oromoo, Tigrigna, English",
    description:
      "Free legal advice, counseling, and referrals to regional EWLA offices and committees for women and child survivors of gender-based violence.",
  },
  {
    id: "RM-03",
    name: "Ethiopian Red Cross Emergency Ambulance",
    operator: "Ethiopian Red Cross Society",
    phone: "907",
    dialHref: "tel:907",
    category: "medical_ambulance",
    coverage: "national",
    coverageLabel: "National",
    tollFree: false,
    confidence: "HIGH",
    languages: "Amharic, English",
    hours: "24/7",
    description:
      "Emergency medical ambulance dispatch and urgent first-aid response for trauma and life-threatening emergencies.",
  },
  {
    id: "RM-10",
    name: "Addis Ababa Police Emergency",
    operator: "Addis Ababa Police Commission",
    phone: "991",
    dialHref: "tel:991",
    altPhone: "+251 11 111 0111",
    category: "police",
    coverage: "addis_ababa",
    coverageLabel: "Addis Ababa",
    tollFree: false,
    confidence: "MEDIUM",
    description:
      "Immediate police emergency dispatch and crime reporting in Addis Ababa, including Women & Child Protection Units.",
  },
  {
    id: "RM-11",
    name: "Ethiopian Federal Police Emergency",
    operator: "Ethiopian Federal Police",
    phone: "861",
    dialHref: "tel:861",
    altPhone: "0111551200",
    category: "police",
    coverage: "outside_addis",
    coverageLabel: "National (outside Addis Ababa)",
    tollFree: false,
    confidence: "MEDIUM",
    description:
      "General emergency police crime reporting and dispatch across regions outside Addis Ababa.",
  },
  {
    id: "RM-02",
    name: "UNHCR Ethiopia GBV Call Centre",
    operator: "UNHCR Ethiopia (with IMC, IRC, RADO, DICAC)",
    phone: "0905012823",
    dialHref: "tel:0905012823",
    altPhone: "+251 11 617 0590",
    category: "gbv_legal",
    coverage: "addis_ababa",
    coverageLabel: "Addis Ababa",
    tollFree: false,
    confidence: "HIGH",
    hours: "Mon–Thu 08:30–17:00 · Fri 08:30–14:00",
    description:
      "Refugee and asylum-seeker GBV case management intake, social worker follow-up, and referrals to health care (CMR/PEP), safe space, and protection.",
  },
  {
    id: "RM-05",
    name: "EHRC Human Rights Violation Reporting Line",
    operator: "Ethiopian Human Rights Commission",
    phone: "7307",
    dialHref: "tel:7307",
    altPhone: "+251 11 550 4031",
    category: "gbv_legal",
    coverage: "national",
    coverageLabel: "National",
    tollFree: true,
    confidence: "MEDIUM",
    description:
      "Toll-free line to report human rights violations affecting women, children, persons with disabilities, refugees, or displaced persons.",
  },
  {
    id: "RM-08",
    name: "MoH / EPHI Public Health & Mental Health Line",
    operator: "Ethiopian Public Health Institute / Ministry of Health",
    phone: "8335",
    dialHref: "tel:8335",
    altPhone: "0112765340",
    category: "mental_health",
    coverage: "national",
    coverageLabel: "National",
    tollFree: false,
    confidence: "MEDIUM",
    languages: "Amharic, English",
    hours: "24/7",
    description:
      "Public health emergency response line and 24/7 mental health support for emotional distress and urgent trauma guidance.",
  },
  {
    id: "RM-09",
    name: "Ministry of Health / Wegen HIV & PEP Hotline",
    operator: "Federal Ministry of Health",
    phone: "952",
    dialHref: "tel:952",
    category: "mental_health",
    coverage: "national",
    coverageLabel: "National",
    tollFree: false,
    confidence: "MEDIUM",
    hours: "Working hours",
    description:
      "Ministry of Health public hotline for HIV counseling, testing information, and health service referrals.",
  },
  {
    id: "RM-06",
    name: "MSI Ethiopia National SRH Call Centre",
    operator: "MSI Reproductive Choices Ethiopia",
    phone: "+251 11 518 4300",
    dialHref: "tel:+251115184300",
    altPhone: "+251 986 079 053",
    category: "srh",
    coverage: "national",
    coverageLabel: "National",
    tollFree: false,
    confidence: "MEDIUM",
    description:
      "Sexual and reproductive health counseling, emergency contraception guidance, safe abortion information, and clinic referrals (also reachable on WhatsApp via +251 986 079 053).",
  },
  {
    id: "RM-07",
    name: "FGAE Clinic Locator & SRH Appointment Line",
    operator: "Family Guidance Association of Ethiopia",
    phone: "+251 11 467 2300",
    dialHref: "tel:+251114672300",
    category: "srh",
    coverage: "national",
    coverageLabel: "National",
    tollFree: false,
    confidence: "MEDIUM",
    description:
      "Sexual and reproductive health clinic locator, emergency contraception support, and confidential appointment booking.",
  },
];
