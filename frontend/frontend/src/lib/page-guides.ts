export interface PageGuideContent {
  title: string;
  summary: string;
  steps: ReadonlyArray<string>;
}

const DEFAULT_GUIDE: PageGuideContent = {
  title: "About this page",
  summary:
    "Explore this section at your own pace. Nothing is shared publicly unless you choose to publish or allow it in Permissions.",
  steps: [
    "Read the options on the screen and pick only what feels helpful right now.",
    "Use the Quick exit button in the top bar anytime to switch immediately to the harmless calendar screen.",
  ],
};

export const PAGE_GUIDES: Record<string, PageGuideContent> = {
  home: {
    title: "Your Home",
    summary:
      "A calm starting point combining quick shortcuts, your daily mood check-in, recent community conversations, and reviewed reading.",
    steps: [
      "Swipe or tap the top cards to jump directly to Circles, Emergency helplines, Walking buddy, or Guidelines.",
      "Under Your mood today, tap an option to save a private mood check-in to your account.",
      "Read recent stories under Around the community, tap Support or Save, or select See more to view all posts.",
      "Scroll to Health & reading for articles authored by verified professionals.",
    ],
  },
  circles: {
    title: "Circles",
    summary:
      "Topic-based support communities where you interact safely under your chosen pseudonym (@handle) without showing your phone number or email.",
    steps: [
      "Browse or search for a topic and tap any circle card to read discussions inside it.",
      "Tap ＋ Create circle to start a new topic space, or All conversations to browse recent posts across every open circle.",
      "Inside a circle, tap Join circle when you are ready to post, support, or write replies.",
    ],
  },
  circle: {
    title: "Circle Room",
    summary:
      "Discussions inside a single Circle. Everyone appears by pseudonym, and verified professionals display an approved badge.",
    steps: [
      "Tap Join circle at the top to unlock posting, liking, and replying in this room.",
      "Tap Start a conversation to share a new post with circle members.",
      "Use Support (heart), Replies, Save (bookmark), or Report on any post card.",
      "Tap a member’s @handle to view their profile or request a private chat.",
    ],
  },
  "new-post": {
    title: "Start a conversation",
    summary:
      "Publishes a new discussion thread inside this Circle using your public pseudonym.",
    steps: [
      "Join the circle first if prompted.",
      "Write a short title and share your question or story.",
      "Tick the visibility confirmation box and tap Publish post.",
    ],
  },
  "new-circle": {
    title: "Create a circle",
    summary:
      "Creates a new topic-based community Circle and automatically joins you as its first member.",
    steps: [
      "Enter a clear circle name and describe who the space is for.",
      "Choose whether anyone signed in can join immediately (Open) or require approval.",
      "Check the confirmation box and tap Create circle.",
    ],
  },
  posts: {
    title: "Around the community",
    summary:
      "Brings together recent conversations from every open circle and any circles you have joined.",
    steps: [
      "Filter by circle name at the top, or tap Saved posts to view only posts you bookmarked.",
      "Sort by Newest or Most supported.",
      "Expand Replies, tap Save, or open a post’s full circle directly from each card.",
    ],
  },
  member: {
    title: "Community member",
    summary:
      "Shows another member’s pseudonymous profile without ever revealing private contact information.",
    steps: [
      "Tap Request a private conversation to send a consent-first chat invite.",
      "Use Block person anytime if you want to stop someone from contacting you.",
    ],
  },
  messages: {
    title: "Private conversations",
    summary:
      "Consent-first 1-to-1 private chat between members and verified support organizations.",
    steps: [
      "Review any incoming conversation request and choose Accept or Decline before messages can pass.",
      "Tap an active conversation card to read and send private replies.",
    ],
  },
  conversation: {
    title: "Private chat",
    summary:
      "Your encrypted-in-transit 1-to-1 thread stored securely on your account.",
    steps: [
      "Type a message once the request has been accepted and tap Send.",
      "You can delete your own messages, block the user, or report unsafe messages at any time.",
    ],
  },
  gatherings: {
    title: "Community gatherings",
    summary:
      "Scheduled group support sessions hosted by verified professionals.",
    steps: [
      "Browse upcoming sessions and tap Register to reserve your spot.",
      "Meeting links remain hidden until you register and qualify to attend.",
    ],
  },
  support: {
    title: "Support & verified centers",
    summary:
      "Helps you find verified Ethiopian hospitals, One-Stop Centers, legal aid clinics, Walking Buddies, and trusted location sharing.",
    steps: [
      "Switch between the tabs at the top for Verified support, Request support, or Professional consultation.",
      "Tap a center on the directory or map and request walking directions inside Adey.",
      "Scroll down for Trusted circle live location sharing and Walking Buddy trip matching.",
    ],
  },
  family: {
    title: "Trusted circle location sharing",
    summary:
      "Shares temporary, consented GPS updates with confirmed trusted contacts when you want someone watching over your trip.",
    steps: [
      "Allow live location sharing consent if prompted, and choose which confirmed contacts can view.",
      "Start a timed share and tap Stop anytime to end access immediately.",
    ],
  },
  buddy: {
    title: "Walking Buddy",
    summary:
      "Matches Fayda-verified community members heading along similar routes and departure windows.",
    steps: [
      "Verify your ID once in My Space → Verification and accept the Walking Buddy safety pledge.",
      "Enter your start area, destination, and time window to create a walk request.",
      "Review suggested matches, accept a buddy, and optionally start a 15-minute live location walk.",
    ],
  },
  report: {
    title: "Request support from a partner",
    summary:
      "Sends a confidential assistance request directly to a verified Ethiopian support organization, and lets you rate service quality.",
    steps: [
      "Choose a verified organization and describe the help you are looking for.",
      "Submit your request; the organization can reply inside Private conversations.",
      "Optionally submit institutional feedback to help monitor quality and accessibility.",
    ],
  },
  consultation: {
    title: "Professional consultation",
    summary:
      "Lets you find human-verified lawyers, counselors, medical/SRH clinicians, and social workers.",
    steps: [
      "Filter by specialty and check public clinic hours or location notes.",
      "Tap Request consultation chat to start a private conversation request with that professional.",
    ],
  },
  emergency: {
    title: "Emergency SOS",
    summary:
      "Alerts your confirmed trusted contacts and 24-hour helpline, attaches live GPS (if allowed), and can record encrypted audio evidence.",
    steps: [
      "Pick Button, Voice, or Shake at the top of the card to choose how you trigger SOS.",
      "Check the details list below the circle to allow trusted contacts, live location, or voice evidence recording.",
      "When needed, double-tap the center circle (or trigger by voice/shake) and tap I am safe when out of danger.",
    ],
  },
  duress: {
    title: "Silent duress",
    summary:
      "Discreetly records up to 2 minutes of encrypted audio, notifies contacts silently, and switches immediately to the My Cycle cover screen.",
    steps: [
      "Allow voice evidence permission once, and set a 4–12 digit Duress PIN in My Space → SOS settings.",
      "Pick Button, Voice, or Shake and trigger from the center circle.",
      "When the My Cycle screen opens, enter your passcode via Log period only when it is safe to unlock.",
    ],
  },
  helplines: {
    title: "Verified emergency helplines",
    summary:
      "Operational Ethiopian emergency, ambulance, police, legal aid, mental health, and SRH phone numbers audited from primary sources.",
    steps: [
      "Filter by support category, coverage area, or Toll-free only at the top.",
      "Read what each hotline offers, check languages and hours, and tap Call to dial directly.",
    ],
  },
  incidents: {
    title: "Private incident diary",
    summary:
      "A private personal record on your account to document events, dates, witnesses, impacts, and voice memos safely.",
    steps: [
      "Allow diary storage consent if asked.",
      "Add structured entries (date, what happened, witnesses, impact) and attach private audio notes if needed.",
      "Edit, delete, or export your own entries anytime.",
    ],
  },
  guidelines: {
    title: "Guidelines & help",
    summary:
      "Plain-language summaries of Ethiopian laws, post-assault healthcare windows, digital safety, and support options.",
    steps: [
      "Filter by category chip (emergency contacts, legal, health, emotional, social) or type a keyword.",
      "Open any card to read the full overview, verified external references, and helpline contacts.",
      "Tap Saved guidelines to view items you bookmarked.",
    ],
  },
  guide: {
    title: "Guide details",
    summary:
      "Shows the full summary, bookmark toggle, source links, and direct phone numbers for a guide or article.",
    steps: [
      "Tap Save / Remove bookmark to store or remove this guide from your library.",
      "Use the source link to read the full official reference or tap any helpline button to call.",
    ],
  },
  reading: {
    title: "Health & professional reading",
    summary:
      "Educational articles, blogs, and guides written by verified professionals and checked by human reviewers.",
    steps: [
      "Filter by topic chip or content type (blog, article, guide, video link).",
      "Tap Read more on any card to open the full post.",
    ],
  },
  saved: {
    title: "Saved reading & guides",
    summary:
      "Your bookmarked guides and saved community conversations in one place.",
    steps: [
      "Tap Open summary to revisit a saved guide, or Remove bookmark when finished.",
      "Open Around the community → Saved posts to browse and unsave forum discussions.",
    ],
  },
  assessment: {
    title: "Relationship check-in",
    summary:
      "A gentle self-reflection tool on boundaries and safety—informational only, never a clinical diagnosis.",
    steps: [
      "Pick Never, Sometimes, or Often on the prompts you want to reflect on, then tap Reflect on my answers.",
      "Leave Save unchecked to reflect statelessly, or check it (with consent) to keep a private history below.",
    ],
  },
  ask: {
    title: "Ask Adey",
    summary:
      "A safety-checked assistant grounded in verified Ethiopian GBV, health, and legal guidance across English, Amharic, Afaan Oromoo, Tigrinya, and Somali.",
    steps: [
      "Type a question or use the microphone button to speak your question and hear Adey’s audio reply.",
      "Toggle Save conversation history on or off depending on your privacy needs.",
      "Review cited sources and quick safety links (like SOS or 7711) if Adey highlights urgent help.",
    ],
  },
  voice: {
    title: "Voice & accessible access",
    summary:
      "Dictate commands or questions by voice, have text read aloud, and navigate Adey hands-free.",
    steps: [
      "Allow browser speech consent in Permissions if asked, then tap Speak to type.",
      "Tap Interpret voice command & go to jump straight to a matching screen, or send your text to Ask Adey.",
    ],
  },
  sms: {
    title: "Feature-phone SMS & USSD preview",
    summary:
      "Shows how a lightweight keypad menu can deliver emergency contacts and support info without mobile data.",
    steps: [
      "Press the keypad choices (Menu, Support, Resources, Exit) to test simulated offline replies.",
    ],
  },
  partner: {
    title: "Institutional inbox",
    summary:
      "Workspace for verified organization team members to review incoming support requests and reply privately.",
    steps: [
      "Open an incoming assistance request to update its status (Reviewing, Accepted, Completed).",
      "Reply cleanly through organization-linked private chat threads.",
    ],
  },
  studio: {
    title: "Professional publishing",
    summary:
      "Editorial workspace where verified professionals submit articles/guides for human review before publication.",
    steps: [
      "Verified professionals fill out the submission form to send new educational content into the review queue.",
      "Reviewers can approve content so it appears publicly in Health & professional reading.",
    ],
  },
  moderation: {
    title: "Moderation & feedback",
    summary:
      "Human review queue for reported community posts, automated advisory safety flags, and escalated reviews.",
    steps: [
      "Moderators review full context before choosing Dismiss, Hide content, or Warn + strike.",
    ],
  },
  insights: {
    title: "Policymaker insights",
    summary:
      "Privacy-safe aggregate dashboard covering user adoption, GBV support demand, regional SOS & Duress counts, and facility equity with k-anonymity suppression.",
    steps: [
      "Filter by reporting window (30 days, 90 days, 12 months, or all time) and switch across Overview, Safety, Equity, and Trends.",
      "Inspect interactive pie/donut charts, stacked regional safety bars, 6-month trends, and export aggregate JSON or CSV reports.",
    ],
  },
  space: {
    title: "My Space",
    summary:
      "Your personal settings hub for language, safety triggers, privacy consents, trusted contacts, pseudonym, and session lock.",
    steps: [
      "Tap any setting button to manage Language, SOS settings, Privacy permissions, Notifications, Contacts, or ID verification.",
      "Update your public @pseudonym, lock all sessions quickly, or permanently delete your account below.",
    ],
  },
  languages: {
    title: "Languages",
    summary:
      "Changes both the interface and localized backend guides across English, አማርኛ, Afaan Oromoo, ትግርኛ, and Soomaali.",
    steps: [
      "Tap a language card to apply and save it immediately to your account.",
    ],
  },
  permissions: {
    title: "Privacy permissions",
    summary:
      "Every sensitive feature (location, live sharing, audio recording, diary, self-assessment history, nearby SOS) requires your separate consent here.",
    steps: [
      "Read each permission’s explanation and what happens if you withdraw it.",
      "Tap Allow or Withdraw anytime—withdrawing takes effect immediately.",
    ],
  },
  contacts: {
    title: "Trusted contacts",
    summary:
      "Manage confirmed contacts who receive your SOS alerts, silent duress pings, or temporary walk shares.",
    steps: [
      "Allow trusted contact sharing consent if asked.",
      "Invite a trusted person by phone (using the confirmation code) or by Adey profile ID, and confirm or revoke anytime.",
    ],
  },
  notifications: {
    title: "Notifications",
    summary:
      "Adey avoids noisy circle/post alerts and only uses notifications if you opt in to receive camouflaged nearby SOS responder alerts.",
    steps: [
      "Allow or turn off Nearby SOS responder alerts using the toggle button.",
      "Read the Camouflaged alerts card below to see how alerts stay disguised as period reminders.",
    ],
  },
  "sos-settings": {
    title: "SOS & Duress settings",
    summary:
      "Sets your Secret Duress PIN, default activation method (Button, Voice, or Shake), repeat ping interval, and nearby alerts.",
    steps: [
      "Save a 4–12 digit Duress PIN so canceling an active duress alert keeps your cover screen protected.",
      "Choose how SOS and Duress trigger, set how often an active alert silently re-pings contacts, and save.",
    ],
  },
  verification: {
    title: "Identity verification",
    summary:
      "Verifies your Fayda identity badge so you can access Walking Buddy trip matching.",
    steps: [
      "If not yet verified, tap Simulate successful verification to activate your Walking Buddy badge.",
      "Open Walking Buddy afterward to request or join verified walks.",
    ],
  },
  professional: {
    title: "Professional portal",
    summary:
      "Workspace for institution-registered professionals to configure their public consultation profile, reply to incoming user chats, and publish guides.",
    steps: [
      "Open User chats to reply privately to consultation conversations started by users.",
      "Use My profile to update your display name, specialty, languages, and bio, and use Publish guides to share verified resources.",
    ],
  },
};

export function getPageGuide(page: string): PageGuideContent {
  return PAGE_GUIDES[page] ?? DEFAULT_GUIDE;
}
