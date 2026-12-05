# BRUH-Enat --- Software Requirements Specification

**Version:** 0.2\
**Status:** Working draft --- baseline requirements\
**Last updated:** 30 November 2026

## 1. Purpose

This document records the initial software requirements for BRUH-Enat.
It is intended to guide implementation and testing. Requirements marked
**TBD** must be refined before the relevant feature is implemented.

## 2. Product scope and platform

-   Primary prototype: web application.
-   Geographic scope: Ethiopia.
-   Additional access channel: a separate SMS-based prototype for people
    without smartphones; detailed requirements are TBD.
-   The system must support guest access for designated features.
-   The system must support pseudonymous public identities.
-   Native mobile capabilities must not be assumed in the web
    application.

## 3. Actors and roles

  -----------------------------------------------------------------------
  Actor                               Description
  ----------------------------------- -----------------------------------
  Guest                               Unauthenticated visitor

  Registered user                     User with an account; may use a
                                      pseudonym publicly

  Restricted-feature user             User who has completed additional
                                      checks required for selected safety
                                      features

  Professional applicant              Person applying for a professional
                                      account

  Verified professional               Professional approved through human
                                      verification

  Organization applicant              Organization applying for a
                                      platform profile

  Verified organization               Organization approved through human
                                      verification

  Human verifier                      Reviews professional and
                                      organization applications

  Moderator                           Reviews reported or automatically
                                      flagged community content

  Administrator                       Manages platform configuration,
                                      accounts, content and operational
                                      workflows
  -----------------------------------------------------------------------

Role permissions and separation of duties are TBD.

## 4. Functional requirements

Priority labels: - **P0:** Foundational requirement or required for a
safe MVP. - **P1:** Important feature; detailed flow pending. - **TBD:**
Priority cannot be responsibly assigned until scope is clarified.

### 4.1 Access, accounts, and verification

-   **FR-001 (P0):** The system shall allow users to access designated
    public information features without creating an account.
-   **FR-002 (P0):** The system shall support registered user accounts.
-   **FR-003 (P0):** The system shall allow a registered user to use a
    pseudonym as their public community identity.
-   **FR-004 (P0):** The system shall separate public profile
    information from private account information.
-   **FR-005 (P0):** The system shall support professional registration
    applications.
-   **FR-006 (P0):** The system shall support organization registration
    applications.
-   **FR-007 (P0):** The system shall provide a human-review workflow
    for professional and organization applications.
-   **FR-008 (P0):** The system shall not display an applicant as
    verified until a human verifier has approved the application after
    contacting the applicant and reviewing appropriate evidence.
-   **FR-009 (P0):** The system shall distinguish pending, approved,
    rejected, and suspended verification states.
-   **FR-010 (P0):** The hackathon prototype shall not integrate with
    Fayda.
-   **FR-011 (P0):** The system shall not treat identity verification as
    proof that a person is safe or trustworthy.

### 4.2 Support directory and map

-   **FR-020 (P1):** The system shall display support-service listings,
    including one-stop centres, police stations, and GBV-specialist
    legal support where reliable information is available.
-   **FR-021 (P1):** The system shall display available location and
    contact information for each listing.
-   **FR-022 (P1):** The system shall identify the verification status
    and last-checked date of a listing.
-   **FR-023 (P1):** The system shall allow a user to choose whether to
    share location for nearby-service discovery.
-   **FR-024 (P1):** The system shall allow users to view registered
    organization and one-stop-centre profiles.
-   **FR-025 (P1):** Where enabled by an organization, the system shall
    allow a user to contact the organization or request in-person
    assistance.
-   **FR-026 (P1):** The system shall not imply that a service is open,
    available, or able to accept a referral unless that information has
    been verified.

### 4.3 Resource library

-   **FR-030 (P1):** The system shall provide categorized resources
    covering emergency contacts and legal, health, emotional, social,
    financial, and other relevant support.
-   **FR-031 (P1):** The system shall store the source/provenance and
    last-verified date for each published resource.
-   **FR-032 (P1):** The system shall support a human review and
    approval step before researched or scraped information becomes
    publicly visible.
-   **FR-033 (P1):** The system shall support updating, correcting, and
    withdrawing outdated or inaccurate resources.

### 4.4 RAG support assistant

-   **FR-040 (P1):** The system shall provide a question-answering
    assistant that retrieves information from an approved knowledge
    base.
-   **FR-041 (P1):** The assistant shall provide source references for
    factual guidance where available.
-   **FR-042 (P1):** The assistant shall communicate uncertainty and
    shall not invent services, contacts, legal provisions, or
    source-backed claims.
-   **FR-043 (P1):** The assistant shall distinguish general information
    from professional legal, medical, or psychological advice.
-   **FR-044 (P1):** The assistant shall provide relevant support
    options when a user asks how to find help.
-   **FR-045 (TBD):** Crisis detection, high-risk response wording, and
    referral behaviour shall be specified and tested before deployment.

### 4.5 Community discussions and moderation

-   **FR-050 (P1):** Registered users shall be able to participate in
    discussion threads using a pseudonymous public identity.
-   **FR-051 (P1):** Users shall be able to report posts and comments.
-   **FR-052 (P1):** Verified professionals shall be able to publish
    forum contributions.
-   **FR-053 (P1):** Verified professionals shall be able to report
    content.
-   **FR-054 (P1):** The system may use automated analysis to flag
    potentially harmful or suspicious content for human review.
-   **FR-055 (P0):** Automated moderation flags shall not, by
    themselves, be represented as a human finding or final decision.
-   **FR-056 (P1):** The system shall provide moderators with a queue of
    reported and automatically flagged content.
-   **FR-057 (TBD):** Blocking, muting, removal, appeals,
    repeat-offender handling, and moderation response times shall be
    specified.

### 4.6 Private messaging

-   **FR-060 (P1):** The system shall support private conversations
    between eligible users.
-   **FR-061 (P1):** The system shall support user-initiated
    conversations with verified professionals.
-   **FR-062 (P0):** A professional shall not be able to initiate an
    unsolicited private conversation with a user.
-   **FR-063 (TBD):** Message requests, blocking, reporting, retention,
    deletion, and notification behaviour shall be specified before
    implementation.

### 4.7 Walking buddy

-   **FR-070 (TBD):** The system is intended to help a user find a
    companion travelling along a similar route.
-   **FR-071 (TBD):** Participation is expected to require registration
    and additional identity/location checks.
-   **FR-072 (P0):** The system shall not present identity or gender
    verification as proof of a participant's safety.
-   **FR-073 (TBD):** Matching, location visibility, consent, meeting
    arrangements, check-ins, cancellation, blocking, and incident
    handling shall be specified before implementation.

### 4.8 App camouflage and quick exit

-   **FR-080 (TBD):** The system is intended to provide a discreet
    camouflage interface resembling a period tracker.
-   **FR-081 (TBD):** The system is intended to provide a quick-exit
    action that switches away from sensitive application content.
-   **FR-082 (P0):** The system shall not claim that quick exit deletes
    browser history, network records, or other device traces.
-   **FR-083 (TBD):** Entry to the real application, return
    authentication, session behaviour, browser history, notifications,
    and failure states shall be specified and tested.
-   **FR-084 (P0):** The system shall communicate platform limitations
    and shall not claim guaranteed concealment.

### 4.9 Duress signal

-   **FR-090 (TBD):** The system is intended to provide a discreet
    duress activation flow.
-   **FR-091 (TBD):** Proposed activation methods include an on-screen
    control, voice trigger, and device-shaking gesture, subject to
    browser/device capability.
-   **FR-092 (TBD):** The proposed flow includes audio recording and a
    user-controlled stop mechanism. Consent, permission, recording
    status, storage, access, deletion, and retention must be specified
    first.
-   **FR-093 (P0):** The system shall not claim that recording continues
    after a tab is backgrounded, the browser is closed, or the device is
    locked unless that behaviour is proven on the supported platform.
-   **FR-094 (TBD):** The system shall define false activation,
    cancellation, recipient, and acknowledgement behaviour.

### 4.10 SOS signal

-   **FR-100 (TBD):** The system is intended to provide an SOS
    activation flow.
-   **FR-101 (TBD):** Proposed activation methods include an on-screen
    control, voice trigger, and device-shaking gesture, subject to
    capability and permission checks.
-   **FR-102 (P0):** The initial referral design shall use one
    designated 24-hour helpline as the default helpline recipient,
    subject to confirming the number, operating model, and ability to
    receive referrals.
-   **FR-103 (TBD):** The system may notify user-selected emergency
    contacts through supported channels.
-   **FR-104 (TBD):** Nearby-user notifications are a proposed
    capability and shall not be implemented until recipient eligibility,
    consent, location exposure, abuse prevention, and response
    expectations are defined.
-   **FR-105 (P0):** The system shall distinguish alert creation,
    attempted delivery, successful delivery, recipient acknowledgement,
    and actual dispatch of assistance.
-   **FR-106 (P0):** The system shall not claim to contact police or
    dispatch emergency services unless a tested integration exists.
-   **FR-107 (TBD):** Repeated notification intervals, escalation,
    cancellation, false alarms, and resolution states shall be
    specified.
-   **FR-108 (P0):** Any recording associated with SOS requires explicit
    permission and a documented data-protection design.

### 4.11 SMS-based access

-   **FR-110 (TBD):** The product shall have a separate SMS-based access
    concept for people without smartphones.
-   **FR-111 (TBD):** The SMS prototype shall define supported
    commands/use cases, language, provider, costs, data handling, and
    fallback behaviour before implementation.
-   **FR-112 (P0):** The SMS system shall not expose sensitive
    information in message previews or responses without considering
    shared-phone and message-access risks.

## 5. Non-functional requirements

-   **NFR-001 --- Privacy:** Collect only data necessary for the feature
    being used.
-   **NFR-002 --- Access control:** Enforce role and permission checks
    on the server, not only in the user interface.
-   **NFR-003 --- Confidentiality:** Protect sensitive account,
    location, message, and safety-event data in transit and at rest.
-   **NFR-004 --- Auditability:** Record administrative verification and
    moderation actions with appropriate access restrictions; avoid
    logging sensitive message or survivor content unnecessarily.
-   **NFR-005 --- Availability:** Public information features should
    degrade gracefully when external data sources or integrations are
    unavailable.
-   **NFR-006 --- Low bandwidth:** Keep core information pages
    lightweight and usable on slower connections.
-   **NFR-007 --- Accessibility:** Design for keyboard navigation,
    screen readers, readable contrast, clear language, and users with
    different abilities.
-   **NFR-008 --- Localization:** The architecture should allow
    Ethiopian languages to be added. Initial supported languages are
    TBD.
-   **NFR-009 --- Data quality:** Show provenance and freshness for
    service listings and resources.
-   **NFR-010 --- Safety:** Design and test misuse, coercion, accidental
    activation, account compromise, and device-discovery scenarios.
-   **NFR-011 --- Transparency:** Clearly label prototype/simulated
    functions and the actual status of alerts and integrations.
-   **NFR-012 --- Browser compatibility:** Detect unsupported browser
    capabilities and provide safe fallbacks rather than silently
    failing.
-   **NFR-013 --- Maintainability:** Keep feature modules and external
    integrations sufficiently separated to support iterative
    development.
-   **NFR-014 --- Data lifecycle:** Define retention, deletion, backup,
    and access rules for sensitive data before collecting it.


### 4.12 Live location sharing

- **FR-120 (P0):** The system shall obtain the user's explicit permission before accessing device location for a location-sharing workflow.
- **FR-121 (P0):** The system shall identify the recipient(s), purpose, and duration before starting a live location-sharing session.
- **FR-122 (P0):** The system shall visibly indicate when live location sharing is active.
- **FR-123 (P0):** The system shall allow the user to stop an active location-sharing session.
- **FR-124 (P0):** The system shall not make a user's live location visible to other users by default.
- **FR-125 (TBD):** The system shall define location-sharing expiry, loss of connectivity, stale-location indicators, and recipient access rules.

### 4.13 Group discussions and video sessions

- **FR-130 (P1):** The system shall support scheduling group discussion sessions for eligible users.
- **FR-131 (TBD):** The system may create or attach a Google Meet meeting link for a scheduled session, subject to integration feasibility.
- **FR-132 (P0):** The system shall restrict access to session details and meeting links to eligible invitees.
- **FR-133 (TBD):** The system shall define participant consent, display-name privacy, host responsibilities, reporting, removal, and confidentiality guidance.

### 4.14 Aggregate statistics for policymakers

- **FR-140 (P1):** The system shall support generating summarized aggregate statistics about reported needs, service gaps, and institutional feedback for authorized policy audiences.
- **FR-141 (P0):** The system shall not expose identifiable user records, private messages, incident diary contents, or individual case histories through policymaker reports.
- **FR-142 (P0):** The system shall apply aggregation and suppression controls to reduce re-identification risk, including for small geographic areas and rare categories.
- **FR-143 (P0):** The system shall document the source, reporting period, and limitations of each published statistic.
- **FR-144 (TBD):** Minimum group sizes, permitted dimensions, export formats, and approval workflow shall be defined before implementation.

### 4.15 Consent management

- **FR-150 (P0):** The system shall request explicit consent before optional collection, storage, or sharing for a stated purpose.
- **FR-151 (P0):** The system shall explain the purpose and relevant data use in understandable language before requesting consent.
- **FR-152 (P0):** The system shall record the consent decision, purpose, and time, using a data-minimizing record.
- **FR-153 (P0):** The system shall prevent a feature from performing an action that requires consent when that consent has not been granted.
- **FR-154 (P0):** The system shall provide a way to withdraw consent for applicable optional processing.
- **FR-155 (P0):** When consent is withdrawn, the system shall stop future processing for the relevant optional purpose where applicable and explain any data that must be retained for a defined reason.
- **FR-156 (P0):** The system shall not bundle unrelated optional purposes into one consent choice.
- **FR-157 (TBD):** The consent catalogue, essential processing basis, re-consent triggers, and deletion consequences shall be defined before implementation.

### 4.16 Relationship self-assessment

- **FR-160 (P1):** The system shall provide an optional self-reflection checklist about potentially abusive or controlling relationship behaviours.
- **FR-161 (P0):** The checklist shall state that it is informational and is not a diagnosis or definitive determination.
- **FR-162 (P0):** The system shall not require users to save their answers.
- **FR-163 (TBD):** Any scoring, interpretation, framework, storage, and safety guidance shall be reviewed before implementation.

### 4.17 Professional educational content

- **FR-170 (P1):** Verified professionals shall be able to submit educational content such as articles, blogs, videos, and other media.
- **FR-171 (P0):** The system shall associate published professional content with its verified author and organization.
- **FR-172 (TBD):** The system shall define whether professional content is published immediately or after editorial review.
- **FR-173 (P1):** The system shall support correcting, unpublishing, or reporting professional content.

### 4.18 Digital incident diary

- **FR-180 (P1):** The system shall allow an eligible user to create private written incident entries.
- **FR-181 (TBD):** The system may support voice recordings as diary attachments, subject to explicit consent and platform capability.
- **FR-182 (P0):** Diary entries shall not be visible to other users or partner institutions by default.
- **FR-183 (TBD):** The system shall define timestamps, edit history, export, backup, deletion, retention, and integrity controls.
- **FR-184 (P0):** The system shall not represent diary records as automatically admissible legal evidence.

### 4.19 Self-care home feed and tools

- **FR-190 (P1):** The home feed shall prioritize supportive and self-care content.
- **FR-191 (P1):** The system shall allow users to access self-care resources without first viewing distressing GBV-related content.
- **FR-192 (TBD):** The system shall define the initial self-care tools, content personalization, and user controls.

### 4.20 Trusted contacts

- **FR-200 (P1):** The system shall allow a user to designate one or more trusted contacts, subject to the agreed account and verification model.
- **FR-201 (P0):** The system shall obtain explicit consent before sharing location or other personal information with a trusted contact.
- **FR-202 (P0):** The system shall allow the user to revoke a trusted contact's access.
- **FR-203 (TBD):** The system shall define invitation/confirmation, recipient verification, notification channels, and shared-phone risks.

### 4.21 Voice-based interaction

- **FR-210 (P1):** The system shall provide voice-based interaction for selected user journeys to support people who have difficulty reading or typing.
- **FR-211 (P0):** Voice features shall have a non-voice alternative where feasible.
- **FR-212 (P0):** The system shall request microphone permission before recording or processing audio.
- **FR-213 (TBD):** The system shall define speech recognition, spoken response, voice navigation, supported languages, processing location, retention, and error handling.

### 4.22 Institutional dashboards

- **FR-220 (P1):** The system shall provide dashboard access to approved partner institutions.
- **FR-221 (P0):** The system shall enforce organization-level data isolation and role-based access.
- **FR-222 (P0):** An institution shall only access information explicitly submitted to it or otherwise authorized for its role.
- **FR-223 (TBD):** The system shall define dashboard functions, referral/request workflows, staff roles, reporting, and audit requirements.

### 4.23 SMS-based access

- **FR-230 (TBD):** The system shall support a limited set of journeys through SMS for feature-phone users.
- **FR-231 (P0):** SMS responses shall consider shared-phone privacy and avoid unnecessarily revealing sensitive information in message previews.
- **FR-232 (TBD):** The system shall define supported commands, language selection, identity model, provider, cost, opt-out, and failure handling.

### 4.24 Private institutional service reviews

- **FR-240 (P1):** The system shall allow users to submit private feedback about services received from an institution.
- **FR-241 (P0):** Such feedback shall not be publicly displayed as a review under the current product proposal.
- **FR-242 (TBD):** The system shall define whether the institution receives identifiable or anonymous feedback and what platform administrators can access.
- **FR-243 (P0):** The system shall warn users not to include unnecessary identifying or sensitive details in feedback.
- **FR-244 (TBD):** The system shall define institutional response, escalation, accessibility categories, and feedback retention.

### 4.25 Multilingual support

- **FR-250 (P1):** The system shall be designed to support at least Amharic, English, Afaan Oromoo, Tigrinya, and Somali.
- **FR-251 (P0):** The system shall not assume that translated legal, health, or safety content is accurate without appropriate review.
- **FR-252 (TBD):** The system shall define language selection, fallback behaviour, translated content coverage, fonts/layout, and language-specific voice support.

### 4.26 Topic-based Circles

- **FR-260 (P1):** The system shall support topic-based communities called Circles.
- **FR-261 (TBD):** The system shall define whether Circle membership is open, approval-based, invitation-based, or restricted by eligibility.
- **FR-262 (P0):** The system shall provide a way to report unsafe content or behaviour in every Circle.
- **FR-263 (P1):** The system shall allow users to control notifications from Circles they join.
- **FR-264 (TBD):** The system shall define Circle ownership, moderation, posting permissions, visibility, and member privacy.

## 6. Data entities --- preliminary

These are conceptual entities only; the database schema is not yet
approved.

-   UserAccount
-   PublicProfile
-   Role / Permission
-   VerificationApplication
-   VerificationEvidenceReference
-   Organization
-   ProfessionalProfile
-   ServiceListing
-   Resource
-   ResourceReview
-   ForumPost
-   ForumComment
-   ContentReport
-   ModerationCase
-   Conversation
-   Message
-   WalkingBuddyRequest
-   SafetyEvent
-   EmergencyContact
-   AlertDelivery
-   ConsentRecord
-   AuditEvent

Sensitive evidence, identity documents, location history, and recordings
should not be added to the data model until necessity, access,
retention, and deletion requirements have been agreed.

## 7. External dependencies and integrations

  -----------------------------------------------------------------------
  Dependency                          Current status
  ----------------------------------- -----------------------------------
  Fayda                               Not integrated in hackathon
                                      prototype; possible future
                                      verification option

  Designated 24-hour helpline         Number, intake process, and
                                      referral acceptance must be
                                      confirmed

  SMS provider                        TBD

  Maps/geocoding provider             TBD

  Service-directory sources           Research and human verification
                                      required

  Browser                             Capability and permission checks
  location/audio/device-motion APIs   required

  SMS/notification delivery           Provider and delivery guarantees
                                      TBD
  -----------------------------------------------------------------------

## 8. Acceptance and release principles

A feature is not ready for release merely because its happy path works.
Its acceptance criteria must include: - Permission denied or
unavailable. - Network unavailable or delayed. - Invalid, missing, or
outdated data. - Accidental activation and cancellation. - Unauthorized
access attempts. - User privacy and data exposure. - Clear user-facing
status when an external action fails. - Human review where the feature
depends on verification or moderation.

## 9. Open requirements register

  ID       Open item
  -------- ------------------------------------------------------------
  TBD-01   Exact guest/registered/restricted-feature access matrix
  TBD-02   Registration, recovery, and pseudonym model
  TBD-03   Walking-buddy verification and end-to-end safety flow
  TBD-04   Confirmed helpline details and referral protocol
  TBD-05   SOS and duress state machines and escalation rules
  TBD-06   Web camouflage and quick-exit feasibility
  TBD-07   Audio recording consent, storage, retention, and deletion
  TBD-08   Moderation policy and moderator permissions
  TBD-09   Professional/organization evidence and approval workflow
  TBD-10   Resource and service verification process
  TBD-11   RAG corpus, source governance, and crisis behaviour
  TBD-12   SMS prototype use cases and provider
  TBD-13   Initial languages and accessibility requirements
  TBD-14   Hackathon MVP prioritization and implementation boundaries

## 10. Change log

-   **0.1 --- 30 November 2026:** Initial actors, scope, functional
    requirement groups, NFRs, preliminary entities, dependencies, and
    open requirements recorded.
