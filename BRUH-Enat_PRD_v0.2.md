# BRUH-Enat --- Product Requirements Document

**Version:** 0.2\
**Status:** Working draft --- initial product scope\
**Last updated:** 30 November 2026

## 1. Product overview

BRUH-Enat is an Ethiopia-focused, survivor-centred digital safety and
support platform. It is intended for women seeking preventative safety
information, women who may be at risk, and survivors of gender-based
violence (GBV). Users must not be required to identify themselves as
survivors to use the platform.

The initial hackathon product is a web application to support rapid
iteration, demonstration, and sharing. A separate SMS-based access
system is also planned for people without smartphones. Its detailed
interaction model and prototype scope are not yet specified.

## 2. Product goals

1.  Help users discover trustworthy GBV-related information and support
    services.
2.  Provide discreet ways to access safety information and request help.
3.  Support safer connections with other users, qualified professionals,
    and verified organizations.
4.  Make relevant resources discoverable across Ethiopia, while clearly
    identifying information that has not yet been verified.
5.  Consider users with limited connectivity, limited literacy,
    disabilities, and non-smartphone access.

## 3. Product principles and constraints

-   **Survivor-centred:** Users retain control over what they disclose
    and which support options they use.
-   **Optional registration:** Public information and other designated
    guest features must not require an account.
-   **Privacy by default:** Collect the minimum information needed for a
    feature; do not expose a user's real identity to other community
    members by default.
-   **Do no harm:** Safety features must account for discovery by an
    abusive or controlling person, false triggers, unsafe referrals, and
    device limitations.
-   **Human verification:** Professionals and organizations must be
    reviewed by a human before receiving verified status.
-   **Clear status:** Distinguish verified information from unverified
    submissions, alerts sent from help dispatched, and automated flags
    from human moderation decisions.
-   **Ethiopian context:** Support nationwide discovery and locally
    relevant services. Do not assume every service is available in every
    region.
-   **Prototype honesty:** Do not represent simulated integrations or
    prototype actions as functioning emergency-service integrations.

## 4. Target users

1.  Women seeking preventative safety tools.
2.  Women experiencing or at risk of GBV.
3.  Survivors seeking information, peer support, or professional
    assistance.
4.  Professionals who provide relevant support.
5.  Organizations and service centres, including one-stop centres.
6.  Human verifiers and platform moderators/administrators.

The platform must not require users to disclose which category describes
them.

## 5. Accounts, identity, and access

### 5.1 Guest access

Users may access designated public features without registering. The
exact guest-access matrix will be specified in the SRS as feature flows
are finalized.

### 5.2 Registered users

Users may register with a pseudonymous public identity. Their public
community identity must be separated from private account and contact
information.

### 5.3 Restricted safety features

SOS, duress, and walking-buddy participation are expected to require an
account and additional checks because they involve identity, location,
contacting others, or emergency escalation. Exact verification
requirements and alternatives remain to be defined.

### 5.4 Fayda

Fayda may be a future verification integration. The hackathon prototype
will not integrate with Fayda. The product must not claim that Fayda
verification proves that a person is safe or trustworthy. Any future use
of identity or gender attributes requires a documented lawful basis,
consent, data-minimization review, and an assessment of what the
integration actually returns.

### 5.5 Professionals and organizations

Professionals and organizations must register and undergo human
verification before being presented as verified. A human verifier
contacts the applicant and checks appropriate supporting evidence before
approval. The verification workflow, evidence types, retention, and
rejection/appeal process remain to be specified.

## 6. Initial feature inventory

The following is the current feature inventory, not a declaration that
every feature will be fully implemented in the hackathon prototype.

### F-01 --- Walking buddy

A user can seek a companion travelling along a similar route,
particularly at night or through places they consider unsafe. The
concept requires identity and gender-related safeguards, location
handling, matching, consent, and accountability. Fayda integration is
out of hackathon scope. Identity verification alone must not be treated
as proof of safety.

### F-02 --- GBV support and guidance assistant (RAG)

A retrieval-augmented assistant helps users find support options and
understand relevant information, including legal frameworks and possible
ways to seek help. It must ground responses in approved sources,
communicate uncertainty, and avoid presenting generic instructions as
universally safe. Crisis handling, source approval, and the limits of
advice require detailed specification.

### F-03 --- Support map and directory

A map helps users discover relevant services such as one-stop centres,
police stations, and legal consultants specializing in GBV. The intended
source is information gathered from the internet and other sources,
subject to verification. Users should be able to identify nearby
services when they choose to share location. Data freshness, accuracy,
service availability, and verification status must be visible.

### F-04 --- Community discussions

A Reddit-like forum allows users to ask questions, share experiences,
and support one another. Professionals may contribute posts and report
content. Users can report posts or comments. Automated moderation may
flag suspicious or potentially harmful content for human review;
automated flags must not be treated as final findings. Anonymous or
pseudonymous participation is supported.

### F-05 --- App camouflage

The application may present a period-tracker-like interface to reduce
suspicion. The proposed concept includes a discreet way to return to the
real application. The exact entry and exit mechanism is unresolved. The
team must assess whether the disguise creates additional risk, what
notifications or browser history reveal, and whether the feature is
feasible and reliable on the target web platform.

### F-06 --- Resource library

A maintained collection of emergency contacts, guides, and resources
covering legal, health, emotional, social, financial, and other relevant
support. Information may be discovered through web research or scraping,
but a human verifier must review and approve updates before publication.
Each resource should have provenance, a verification date, and a
review/update status.

### F-07 --- Quick exit

A one-action exit moves the user away from the sensitive application
view to the camouflage experience. The exact behaviour, browser
limitations, session handling, and return mechanism are unresolved.
Quick exit must not be described as deleting browser history or
guaranteeing concealment.

### F-08 --- Duress signal

A discreet action may indicate that a user feels unsafe without
necessarily initiating a full SOS. Proposed triggers include voice, a
button, or device shaking. The concept includes audio recording and a
stop mechanism such as a code word or PIN. Recording consent, browser
permissions, background behaviour, storage, access, deletion, and
false-trigger handling are unresolved. Recording must not be assumed to
continue reliably when a browser is backgrounded or closed.

### F-09 --- SOS signal

A user can initiate an emergency alert using a button, voice, or shaking
gesture. The proposed response includes audio recording, notifying the
designated 24-hour helpline, notifying emergency contacts through
available channels, and potentially alerting nearby users. Repeated
notifications may occur at defined intervals until the situation is
resolved. The initial referral plan is one designated 24-hour helpline
by default; automatic police dispatch and broad referrals are not in the
initial scope. Actual integration and acknowledgement capabilities must
be verified. The interface must distinguish an alert being sent,
received, acknowledged, and help being dispatched.

### F-10 --- Private chat

Users can privately communicate with other survivors/users and
professionals. Only users may initiate conversations with professionals;
professionals cannot initiate unsolicited conversations with users.
Identity exposure, message requests, blocking, reporting, retention, and
safety controls require further specification.

### F-11 --- SMS-based access

A separate SMS-based system is planned for people without smartphones.
The hackathon team expects to prototype a limited subset because many
app features do not translate to SMS. Supported use cases, language,
short-code/number, provider integration, costs, and data handling are
TBD.

## 7. Organization and service-centre interaction

Users should be able to view profiles for registered organizations and
one-stop centres. Depending on the organization, users may: - View
service information and location. - Choose to visit the physical
location. - Contact the organization or its administrators. - Request
in-person assistance where the organization offers that option.

Only organizations that have completed human verification should be
labelled verified. The platform must not imply that every listed centre
accepts referrals or offers every service.

## 8. Out of scope or not yet committed

-   Fayda integration in the hackathon prototype.
-   Automatic police dispatch.
-   Direct SOS referral to multiple organizations.
-   Claims that identity verification guarantees a walking buddy is
    safe.
-   Claims that browser-based recording, shaking detection, or
    camouflage work in every browser/device state.
-   Unreviewed scraped information being published automatically.
-   A commitment to fully implement every listed feature in the
    hackathon build.

## 9. Key product risks

  -----------------------------------------------------------------------
  Risk                                Product response
  ----------------------------------- -----------------------------------
  Abuser discovers app or             Threat-model discreet access,
  notifications                       notifications, browser traces, and
                                      session behaviour

  Unsafe or malicious walking-buddy   Layered safeguards; never rely on
  participant                         identity verification alone

  Incorrect legal/health/safety       Approved sources, clear
  guidance                            limitations, human review, and
                                      escalation to qualified services

  Incorrect service listing           Provenance, verification status,
                                      last-checked date,
                                      correction/report path

  Harmful forum advice or harassment  Reporting, moderation queue, human
                                      review, blocking and enforcement
                                      policy

  False or unacknowledged SOS         Clear alert states,
                                      cancellation/false-alarm flow,
                                      delivery status and fallback design

  Sensitive recording is discovered   Explicit consent, minimization,
  or leaked                           access control, retention/deletion
                                      policy, secure storage

  Web platform cannot perform native  Capability checks and honest
  functions                           fallback behaviour; avoid
                                      unsupported promises
  -----------------------------------------------------------------------


## 12. Additional feature inventory — second batch

These features extend the initial inventory. They are recorded as proposed capabilities; detailed flows, feasibility, priorities, and acceptance criteria remain subject to clarification.

### F-12 — Live location sharing
A user may share their live location with consent. Sharing should be limited to the recipient(s) and duration selected by the user, with a clear indication that sharing is active and a way to stop it. The exact use cases (walking buddy, trusted contact, SOS, or other) are TBD.

### F-13 — Group discussions and online video sessions
The platform may schedule online group discussions for survivors, using Google Meet as the proposed video-conferencing service. Participant eligibility, group confidentiality, host/moderator responsibilities, meeting access, and whether the platform creates or merely links to meetings are TBD.

### F-14 — Anonymous aggregate statistics for policymakers
The platform may produce summarized statistics to help policymakers understand service gaps, survivor-reported needs, and areas where laws or institutional responses may be failing. Outputs must be aggregate and designed to prevent re-identification. Individual incident diaries, private messages, identities, and identifiable case details must not be exposed through these reports.

### F-15 — Consent-first data and feature access
The platform must ask for explicit consent before collecting, storing, or sharing data for purposes that require consent. Consent should be specific to the purpose, understandable, recorded, and withdrawable where applicable. Features that depend on a permission or consent that has not been granted must remain unavailable or operate in a clearly explained limited mode. The exact consent taxonomy and treatment of essential account/security processing are TBD.

### F-16 — Self-assessment checklist
A user may complete a checklist to reflect on whether behaviours in a relationship may be abusive or controlling. It must be framed as an informational self-reflection tool, not a diagnosis, legal determination, or substitute for professional support. The content, scoring (if any), safety messaging, and whether answers are stored are TBD.

### F-17 — Professional educational content
Verified professionals associated with partner centres may create and publish educational content such as articles, blogs, videos, and other media to support survivors. Author verification, editorial review, content categories, moderation, corrections, and takedown processes are TBD.

### F-18 — Digital incident diary
Users may record incidents in written form and/or as voice recordings to maintain a personal record of events such as harassment or abuse. The diary should be private and user-controlled. Evidence export, timestamps, tamper-evidence, retention, backup, deletion, and device-discovery risks require detailed design. The product must not promise legal admissibility.

### F-19 — Self-care home feed and tools
The home experience should prioritize self-care and supportive content so that users are not immediately overwhelmed by distressing material. Additional self-care tools may be included. Content personalization, user controls, crisis-content handling, and the exact tools are TBD.

### F-20 — Trusted-contact location sharing
A user may share their location with a trusted contact. The user selects the contact and controls when sharing starts and stops. This may overlap with F-12; whether these are one shared capability with different entry points or separate workflows is TBD.

### F-21 — Voice-based interaction
Voice interaction should help users with low literacy or difficulty typing. The exact capabilities (voice navigation, speech-to-text, spoken responses, voice commands, or all of these), supported languages, consent, and privacy behaviour are TBD. Voice must not be the only way to use a feature.

### F-22 — Institutional dashboards
Partner one-stop centres and other approved legal, health, or support institutions may have dashboards to manage their institutional presence and relevant platform workflows. Each institution must only access information and actions explicitly authorized for its role. Dashboard data scope, case/referral workflows, and aggregate reporting are TBD.

### F-23 — SMS-based access
The SMS channel is intended to support people using feature phones. It is a separate access channel with a limited subset of app capabilities. Supported journeys, language, provider, costs, shared-phone risks, and integration are TBD. This expands the earlier F-11 concept rather than creating a separate product commitment.

### F-24 — Private institutional service reviews
Users may submit feedback about services they received from one-stop centres and other institutions, including service quality, missing services, and accessibility for people with disabilities. The current proposal is for feedback to be sent privately to the relevant institution rather than published as public reviews. Whether platform administrators can inspect, moderate, or escalate feedback is TBD. The platform must protect the reviewer's identity and avoid exposing sensitive case details unnecessarily.

### F-25 — Multilingual support
The intended minimum language set is Amharic, English, Afaan Oromoo, Tigrinya, and Somali. Translation quality, right-to-left or script-specific layout needs, voice support by language, and which content must be available in every language are TBD.

### F-26 — Topic-based Circles
Users may join topic-based communities inspired by subreddit-style spaces. Members may receive notifications about activity in Circles they join. The meaning of “no moderator when you join” needs clarification: it may mean open membership without approval, or a Circle with no assigned moderator. Membership privacy, posting permissions, reporting, safety escalation, and notification controls remain to be specified.

## 13. Additional product considerations

- **Consent and permissions:** Consent must be purpose-specific and understandable. Refusing optional data use must not unnecessarily block unrelated features. Withdrawal should stop future processing for the relevant purpose where technically and legally applicable.
- **Location:** Location sharing must be explicit, recipient-specific, purpose-specific, and time-bounded. The user must be able to see and stop active sharing.
- **Sensitive records:** Incident diary entries and voice recordings require a separate privacy and retention design from ordinary profile data.
- **Institutional data separation:** Organizations must not be able to browse users, private messages, diaries, or case details merely because they are partner institutions.
- **Aggregate reporting:** Statistical outputs should use aggregation, suppression thresholds, and review for re-identification risk, especially for small geographic areas or rare incident categories.
- **Community governance:** Circles and group sessions still need a safety/reporting path even if membership is open or there is no assigned moderator.

## 14. Additional open decisions

- What are the distinct use cases for live location sharing, and who can receive location?
- Are Google Meet sessions created through an integration or scheduled as external meeting links?
- What is the minimum group size and suppression rule for policymaker statistics?
- Which consent purposes are separate, and what happens when consent is withdrawn?
- Is the self-assessment checklist based on an established, reviewed framework?
- Can professionals publish directly, or does content require editorial approval?
- What protections and export options should the incident diary provide?
- Which self-care tools are intended for the first release?
- Which voice capabilities are in scope, and for which languages?
- What exactly can each institution see and manage in its dashboard?
- What SMS journeys will be included in the prototype?
- Who can view, respond to, and escalate private institutional feedback?
- Does “no moderator when you join” mean no membership approval or no moderation?
- What notification controls will Circles provide?

## 15. Consolidated open decisions

The following will be resolved as feature flows are discussed: - Exact
guest versus registered versus verified-user access per feature. -
Registration and account recovery requirements. - Walking-buddy
matching, verification, meeting, check-in, cancellation, and incident
flows. - SOS and duress triggers, recipients, delivery channels,
acknowledgement, cancellation, and escalation timing. - Camouflage
entry/exit and realistic browser security limitations. - Forum
anonymity, moderation policy, and professional roles. - Private-chat
initiation, requests, blocking, reporting, and retention. - RAG approved
corpus, source hierarchy, crisis handling, and refusal/escalation
behaviour. - Resource verification workflow and update schedule. - Map
data sources, geographic coverage, and verification labels. - SMS
prototype scope and provider feasibility. - MVP prioritization against
hackathon time and team capacity.

## 16. Change log

- **0.2 — 30 November 2026:** Added the second feature batch and recorded associated product considerations and open decisions.

-   **0.1 --- 30 November 2026:** Initial product scope and confirmed
    foundational decisions captured. Feature details remain subject to
    discovery and safety review.
