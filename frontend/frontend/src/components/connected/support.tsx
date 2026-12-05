"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/ui/icon";
import { Spinner } from "@/components/ui/spinner";
import { useAuth } from "@/context/AuthContext";
import { useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { useFeatures } from "@/components/features/feature-provider";
import { apiClient, ApiError } from "@/lib/api-client";
import type { DirectionsResponse, Place, Position } from "@/types/community";
import type {
  AssistanceRequestResponse,
  PublicOrganizationItem,
  PublicProfessionalItem,
  ServiceListingItem,
} from "@/types/phase2";
import type { ConversationItem } from "@/types/phase3";
import type {
  LocationShareItem,
  TrustedContactItem,
  WalkingBuddyMatchItem,
  WalkingBuddyRequestItem,
} from "@/types/phase4";
import type {
  AssistanceRequestSummaryItem,
  HelpCategoryOption,
} from "@/types/phase5";
import { Card } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Empty,
  Go,
  Notice,
  Tabs,
  Title,
  value,
  route,
} from "@/components/features/shared";
import { LiveMap, MapKindIcon, mapColors, type MapPin } from "./live-map";
import { connectionError } from "./use-community";

function distance(
  a: { lat: number; lng: number },
  b: { lat: number; lng: number },
) {
  const rad = (n: number) => (n * Math.PI) / 180;
  const h =
    Math.sin(rad(b.lat - a.lat) / 2) ** 2 +
    Math.cos(rad(a.lat)) *
      Math.cos(rad(b.lat)) *
      Math.sin(rad(b.lng - a.lng) / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - Math.min(1, h)));
}
export function ConnectedSupport({
  page,
  id,
}: {
  page: string;
  id?: string;
}) {
  const { t } = useFeatures(),
    tr = useUiTranslation();
  return (
    <section className="support-page">
      <Title title={t("support")} description={tr("Choose the kind of support you want.")} />
      <Tabs
        active={page === "family" ? "support" : page}
        items={[
          ["support", tr("Support centers")],
          ["buddy", t("buddy")],
          ["report", t("report")],
          ["consultation", t("consultation")],
        ]}
      />
      {page === "buddy" ? (
        <WalkingBuddyPanel />
      ) : page === "report" ? (
        <RequestSupportPanel key={id ?? "organizations"} id={id} />
      ) : page === "consultation" ? (
        <ConsultationPanel key={id ?? "directory"} id={id} />
      ) : page === "family" ? (
        <FamilyLocations />
      ) : (
        <>
          <PlacesDirectory />
          <VerifiedReferrals />
        </>
      )}
    </section>
  );
}

const ORG_FILTER_TYPES = [
  "all",
  "one_stop_centre",
  "legal_aid",
  "health_facility",
  "shelter",
  "ngo",
  "police_unit",
] as const;

const REVIEW_MISSING_SERVICE_OPTIONS = [
  "sign_language_interpreter",
  "childcare",
  "legal_counsel",
  "medical_supplies",
  "shelter_bed",
] as const;

const REVIEW_ACCESSIBILITY_ISSUE_OPTIONS = [
  "no_ramp",
  "no_private_room",
  "limited_hours",
  "language_barrier",
] as const;

function contactField(info: Record<string, unknown> | undefined, key: string): string | null {
  const raw = info?.[key];
  return typeof raw === "string" && raw.trim() ? raw.trim() : null;
}

function RequestSupportPanel({ id }: { id?: string }) {
  const tr = useUiTranslation();
  const language = useLanguage();
  const router = useRouter();
  const { user } = useAuth();
  const userIsGuest = user?.isGuest ?? false;

  const [organizations, setOrganizations] = useState<PublicOrganizationItem[] | null>(null);
  const [selectedOrg, setSelectedOrg] = useState<PublicOrganizationItem | null>(null);
  const [orgLoading, setOrgLoading] = useState(Boolean(id));
  const [orgTypeFilter, setOrgTypeFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [showMyRequests, setShowMyRequests] = useState(false);
  const [supportConversations, setSupportConversations] = useState<ConversationItem[] | null>(null);
  const [myRequests, setMyRequests] = useState<AssistanceRequestSummaryItem[]>([]);
  const [requestsLoading, setRequestsLoading] = useState(false);
  const [startingChat, setStartingChat] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [reviewOpen, setReviewOpen] = useState(false);
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [missingServices, setMissingServices] = useState<string[]>([]);
  const [accessibilityIssues, setAccessibilityIssues] = useState<string[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    apiClient.directory
      .organizations({ lang: language }, { signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) {
          setOrganizations(res.organizations);
          setError(null);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setOrganizations([]);
          setError(tr("Could not load verified organizations right now."));
        }
      });
    return () => controller.abort();
  }, [language, tr]);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    apiClient.directory
      .organization(id, { lang: language })
      .then((res) => {
        if (!cancelled) {
          setSelectedOrg(res.organization);
          setOrgLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSelectedOrg(null);
          setOrgLoading(false);
          setError(tr("Organization profile could not be found."));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [id, language, tr]);

  useEffect(() => {
    if (!reviewOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !reviewBusy) setReviewOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [reviewOpen, reviewBusy]);

  const loadMySupportRequests = useCallback(async () => {
    if (userIsGuest) {
      setSupportConversations([]);
      setMyRequests([]);
      return;
    }
    setRequestsLoading(true);
    setError(null);
    try {
      const [msgRes, reqRes] = await Promise.all([
        apiClient.messages.list(),
        apiClient.directory.myRequests().catch(() => ({ requests: [] as AssistanceRequestSummaryItem[] })),
      ]);
      setSupportConversations(
        msgRes.conversations.filter(
          (c) => c.conversation_type === "user_to_organization" || Boolean(c.organization_id),
        ),
      );
      setMyRequests(reqRes.requests);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not load your support requests."),
      );
    } finally {
      setRequestsLoading(false);
    }
  }, [tr, userIsGuest]);

  useEffect(() => {
    if (userIsGuest) return;
    let cancelled = false;
    queueMicrotask(() => {
      if (!cancelled) void loadMySupportRequests();
    });
    return () => {
      cancelled = true;
    };
  }, [userIsGuest, loadMySupportRequests]);

  async function startOrgSupportChat(org: PublicOrganizationItem) {
    setStartingChat(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.messages.startOrganization(org.id);
      router.push(route("conversation", res.conversation.id));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not open support chat with this organization."),
      );
      setStartingChat(false);
    }
  }

  function toggleTag(list: string[], setList: (next: string[]) => void, valueTag: string) {
    setList(
      list.includes(valueTag) ? list.filter((item) => item !== valueTag) : [...list, valueTag],
    );
  }

  async function submitOrganizationReview(form: HTMLFormElement, orgId: string) {
    const fd = new FormData(form);
    setReviewBusy(true);
    setReviewError(null);
    try {
      const res = await apiClient.institutions.submitReview({
        orgId,
        serviceQualityScore: Number(value(fd, "serviceQualityScore")),
        accessibilityScore: Number(value(fd, "accessibilityScore")),
        missingServices,
        accessibilityIssues,
        comment: value(fd, "comment") || null,
        escalateToAdmin: fd.get("escalateToAdmin") === "on",
      });
      form.reset();
      setMissingServices([]);
      setAccessibilityIssues([]);
      setReviewOpen(false);
      setNotice(
        res.review.privacy_warning
          ? `${tr("Private feedback submitted.")} ${res.review.privacy_warning}`
          : tr("Private institutional feedback submitted anonymously."),
      );
    } catch (err) {
      setReviewError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not submit feedback."),
      );
    } finally {
      setReviewBusy(false);
    }
  }

  const supportConvOrgIds = new Set(
    (supportConversations ?? []).map((c) => c.organization_id).filter(Boolean),
  );
  const standaloneRequests = myRequests.filter(
    (req) => !supportConvOrgIds.has(req.organization_id),
  );
  const totalRequestCount = (supportConversations?.length ?? 0) + standaloneRequests.length;

  if (showMyRequests) {
    return (
      <>
        <div className="consult-header-row">
          <div>
            <h2>{tr("My support requests")}</h2>
            <p className="field-hint">
              {tr("Continue any support request chat or check status updates from partner organizations.")}
            </p>
          </div>
          <Button
            variant="secondary"
            onClick={() => {
              setShowMyRequests(false);
              setError(null);
            }}
          >
            {tr("Back to organizations")}
          </Button>
        </div>
        {error && <Alert>{error}</Alert>}
        {userIsGuest ? (
          <Card>
            <p>{tr("Sign in to view and continue your support requests.")}</p>
            <div className="action-row">
              <ButtonLink href={`/signin?next=${encodeURIComponent(route("report"))}`}>
                {tr("Sign in")}
              </ButtonLink>
            </div>
          </Card>
        ) : requestsLoading || supportConversations === null ? (
          <Skeleton label={tr("Loading your support requests…")} />
        ) : totalRequestCount === 0 ? (
          <Card>
            <Empty>{tr("You have not submitted any support requests yet.")}</Empty>
            <Button onClick={() => setShowMyRequests(false)}>
              {tr("Browse organizations")}
            </Button>
          </Card>
        ) : (
          <div className="consult-grid">
            {supportConversations.map((c) => {
              const title = c.organization_name || c.peer.display_name || `@${c.peer.pseudonym_handle}`;
              return (
                <Card interactive key={c.id} className="consult-card">
                  <div>
                    <span className="eyebrow">
                      {tr.label(c.organization_type || "organization")}
                    </span>
                    <h3>{title}</h3>
                    <p className="status-pill">{tr.label(c.status)}</p>
                    <p className="field-hint">
                      {tr("Last updated")}: {new Date(c.updated_at).toLocaleString(tr.locale)}
                    </p>
                  </div>
                  <Go overlay page="conversation" id={c.id}>
                    {tr("Continue conversation")}
                  </Go>
                </Card>
              );
            })}
            {standaloneRequests.map((req) => (
              <Card interactive key={req.id} className="consult-card">
                <div>
                  <span className="eyebrow">{tr("Assistance request")}</span>
                  <h3>{req.organization_name}</h3>
                  <p className="status-pill">{tr.label(req.status)}</p>
                  <p className="field-hint">
                    {new Date(req.created_at).toLocaleString(tr.locale)}
                  </p>
                </div>
                <Go overlay page="report" id={req.organization_id}>
                  {tr("View organization")}
                </Go>
              </Card>
            ))}
          </div>
        )}
      </>
    );
  }

  if (id) {
    if (orgLoading) return <Skeleton label={tr("Loading organization profile…")} />;
    if (!selectedOrg) {
      return (
        <Card>
          <Empty>{error || tr("Organization profile could not be found.")}</Empty>
          <Go page="report">{tr("Back to organizations")}</Go>
        </Card>
      );
    }

    const phone = contactField(selectedOrg.public_contact_info, "phone");
    const email = contactField(selectedOrg.public_contact_info, "email");
    const address = contactField(selectedOrg.public_contact_info, "address");
    const hours = contactField(selectedOrg.public_contact_info, "hours");
    const telHref = extractPhoneHref(phone);
    const locationParts = [
      address,
      [selectedOrg.woreda ? `${tr("Woreda")} ${selectedOrg.woreda}` : null, selectedOrg.zone, selectedOrg.region]
        .filter(Boolean)
        .join(", "),
    ].filter(Boolean);

    return (
      <>
        <div className="consult-header-row">
          <Go page="report">{tr("All organizations")}</Go>
          <Button
            variant="secondary"
            onClick={() => {
              setShowMyRequests(true);
              void loadMySupportRequests();
            }}
          >
            {tr("My support requests")}
            {totalRequestCount > 0 ? ` (${totalRequestCount})` : ""}
          </Button>
        </div>
        {error && <Alert>{error}</Alert>}
        {notice && (
          <p className="status-pill" role="status">
            {notice}
          </p>
        )}
        <Card className="consult-profile-card">
          <div className="consult-profile-hero">
            <div className="org-profile-emblem" aria-hidden="true">
              <Icon name="shield" />
            </div>
            <div>
              <span className="eyebrow">
                {tr.label(selectedOrg.org_type)} · {tr("Verified organization")}
              </span>
              <h2>{selectedOrg.name}</h2>
              {(selectedOrg.region || selectedOrg.zone) && (
                <p className="field-hint">
                  {[selectedOrg.zone, selectedOrg.region].filter(Boolean).join(", ")}
                </p>
              )}
              {selectedOrg.services_offered.length > 0 && (
                <div className="consult-lang-list">
                  {selectedOrg.services_offered.map((svc) => (
                    <span key={svc} className="place-badge">
                      {tr.label(svc)}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="consult-details-grid">
            <div className="consult-detail-box">
              <h3>{tr("About & services")}</h3>
              <p>
                {selectedOrg.description.text ||
                  tr("Verified partner organization providing survivor-centered support.")}
              </p>
            </div>
            <div className="consult-detail-box">
              <h3>{tr("Where they can be found")}</h3>
              <p>
                {locationParts.length > 0
                  ? locationParts.join(" · ")
                  : tr("Support coordinated confidentially through Adey.")}
              </p>
              {hours && <p className="field-hint">{hours}</p>}
            </div>
            <div className="consult-detail-box">
              <h3>{tr("Public contact")}</h3>
              <p>
                {phone || email
                  ? [phone, email].filter(Boolean).join(" · ")
                  : tr("Available through private support chat.")}
              </p>
              {telHref && (
                <div className="action-row">
                  <a className="btn-link" href={telHref}>
                    {tr("Call office")}
                  </a>
                </div>
              )}
            </div>
            <div className="consult-detail-box">
              <h3>{tr("Accessibility & verification")}</h3>
              {selectedOrg.accessibility_tags.length > 0 ? (
                <div className="consult-lang-list">
                  {selectedOrg.accessibility_tags.map((tag) => (
                    <span key={tag} className="place-badge">
                      {tr.label(tag)}
                    </span>
                  ))}
                </div>
              ) : (
                <p>{tr("Human-verified partner listing.")}</p>
              )}
              {selectedOrg.verified_at && (
                <p className="field-hint">
                  {tr("Verified")}: {new Date(selectedOrg.verified_at).toLocaleDateString(tr.locale)}
                </p>
              )}
            </div>
          </div>

          <div className="action-row">
            {userIsGuest ? (
              <>
                <ButtonLink
                  href={`/signin?next=${encodeURIComponent(route("report", selectedOrg.id))}`}
                >
                  {tr("Sign in to request support")}
                </ButtonLink>
                <ButtonLink
                  variant="secondary"
                  href={`/signin?next=${encodeURIComponent(route("report", selectedOrg.id))}`}
                >
                  {tr("Review institution")}
                </ButtonLink>
              </>
            ) : (
              <>
                <Button
                  variant="primary"
                  loading={startingChat}
                  disabled={!selectedOrg.allows_assistance_requests}
                  onClick={() => void startOrgSupportChat(selectedOrg)}
                >
                  {tr("Request support")}
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => {
                    setReviewError(null);
                    setReviewOpen(true);
                  }}
                >
                  {tr("Review institution")}
                </Button>
              </>
            )}
          </div>
          {!selectedOrg.allows_assistance_requests && (
            <p className="field-hint">
              {tr("Online support chat is currently paused for this organization; use the public contact details above.")}
            </p>
          )}
        </Card>

        {reviewOpen && (
          <div
            className="buddy-modal-backdrop"
            onClick={() => {
              if (!reviewBusy) setReviewOpen(false);
            }}
          >
            <div
              className="buddy-modal card"
              role="dialog"
              aria-modal="true"
              aria-labelledby="org-review-modal-title"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="consult-header-row">
                <h2 id="org-review-modal-title">{tr("Review institution")}</h2>
                <Button
                  variant="quiet"
                  disabled={reviewBusy}
                  onClick={() => setReviewOpen(false)}
                >
                  {tr("Close")}
                </Button>
              </div>
              <p className="field-hint">
                {tr(
                  "Share anonymous service quality or accessibility feedback with",
                )}{" "}
                <strong>{selectedOrg.name}</strong>.{" "}
                {tr("Your identity is never shared with the institution.")}
              </p>
              {reviewError && <Alert>{reviewError}</Alert>}
              <form
                className="feature-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  void submitOrganizationReview(e.currentTarget, selectedOrg.id);
                }}
              >
                <fieldset disabled={reviewBusy}>
                  <div className="buddy-time-grid">
                    <label className="field">
                      {tr("Service quality (1–5)")}
                      <select className="input" name="serviceQualityScore" defaultValue="4">
                        {[1, 2, 3, 4, 5].map((n) => (
                          <option key={n} value={n}>
                            {n}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="field">
                      {tr("Accessibility (1–5)")}
                      <select className="input" name="accessibilityScore" defaultValue="4">
                        {[1, 2, 3, 4, 5].map((n) => (
                          <option key={n} value={n}>
                            {n}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>

                  <div className="field">
                    <span>{tr("Missing services (optional)")}</span>
                    <div className="review-chip-grid">
                      {REVIEW_MISSING_SERVICE_OPTIONS.map((tag) => (
                        <label key={tag} className="review-chip">
                          <input
                            type="checkbox"
                            checked={missingServices.includes(tag)}
                            onChange={() =>
                              toggleTag(missingServices, setMissingServices, tag)
                            }
                          />
                          <span>{tr.label(tag)}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <div className="field">
                    <span>{tr("Accessibility barriers (optional)")}</span>
                    <div className="review-chip-grid">
                      {REVIEW_ACCESSIBILITY_ISSUE_OPTIONS.map((tag) => (
                        <label key={tag} className="review-chip">
                          <input
                            type="checkbox"
                            checked={accessibilityIssues.includes(tag)}
                            onChange={() =>
                              toggleTag(accessibilityIssues, setAccessibilityIssues, tag)
                            }
                          />
                          <span>{tr.label(tag)}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <label className="field">
                    {tr("Comments (optional; avoid names or phone numbers)")}
                    <textarea className="input" name="comment" rows={3} maxLength={1500} />
                  </label>
                  <label className="check-label">
                    <input type="checkbox" name="escalateToAdmin" />
                    {tr("Escalate systemic barrier to platform oversight")}
                  </label>
                  <div className="action-row">
                    <Button
                      variant="secondary"
                      disabled={reviewBusy}
                      onClick={() => setReviewOpen(false)}
                    >
                      {tr("Cancel")}
                    </Button>
                    <Button type="submit" loading={reviewBusy}>
                      {tr("Submit anonymous feedback")}
                    </Button>
                  </div>
                </fieldset>
              </form>
            </div>
          </div>
        )}
      </>
    );
  }

  const needle = search.trim().toLowerCase();
  const visibleOrgTypes = ORG_FILTER_TYPES.filter(
    (t) =>
      t === "all" || (organizations ?? []).some((org) => org.org_type === t),
  );
  const filtered = (organizations ?? []).filter((org) => {
    const typeMatch = orgTypeFilter === "all" || org.org_type === orgTypeFilter;
    if (!typeMatch) return false;
    if (!needle) return true;
    return [
      org.name,
      org.org_type,
      tr.label(org.org_type),
      org.region ?? "",
      org.zone ?? "",
      org.woreda ?? "",
      org.description.text,
      org.services_offered.map((s) => tr.label(s)).join(" "),
      org.accessibility_tags.map((a) => tr.label(a)).join(" "),
    ]
      .join(" ")
      .toLowerCase()
      .includes(needle);
  });

  return (
    <>
      <div className="consult-header-row">
        <div>
          <h2>{tr("Request support from a verified organization")}</h2>
          <p className="field-hint">
            {tr(
              "Choose a demo partner organization to view their public profile, request confidential support via chat, or leave anonymous feedback.",
            )}
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setShowMyRequests(true);
            void loadMySupportRequests();
          }}
        >
          {tr("My support requests")}
          {totalRequestCount > 0 ? ` (${totalRequestCount})` : ""}
        </Button>
      </div>

      {error && <Alert>{error}</Alert>}

      <div className="filter-row">
        <label className="field">
          {tr("Find an organization")}
          <input
            className="input"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={tr("Search by name, region, service, or type…")}
          />
        </label>
      </div>

      {visibleOrgTypes.length > 1 && (
        <div className="reading-topic-chips" role="group" aria-label={tr("Organization type")}>
          {visibleOrgTypes.map((typeKey) => (
            <button
              key={typeKey}
              type="button"
              aria-pressed={orgTypeFilter === typeKey}
              onClick={() => setOrgTypeFilter(typeKey)}
            >
              {tr.label(typeKey)}
            </button>
          ))}
        </div>
      )}

      {organizations === null ? (
        <Skeleton label={tr("Loading organizations…")} />
      ) : filtered.length === 0 ? (
        <div className="support-empty-fallback">
          <Empty>{tr("No verified organizations match your filter.")}</Empty>
          {(orgTypeFilter !== "all" || search) && (
            <Button
              variant="secondary"
              onClick={() => {
                setOrgTypeFilter("all");
                setSearch("");
              }}
            >
              {tr("Clear filters")}
            </Button>
          )}
        </div>
      ) : (
        <div className="consult-grid">
          {filtered.map((org) => {
            const loc = [org.zone, org.region].filter(Boolean).join(", ");
            return (
              <Card interactive key={org.id} className="consult-card">
                <div>
                  <div className="consult-card-top">
                    <div className="org-hero-emblem" aria-hidden="true">
                      <Icon name="shield" />
                    </div>
                    <div>
                      <span className="eyebrow">
                        {tr.label(org.org_type)} · {tr("Verified")}
                      </span>
                      <h3>{org.name}</h3>
                    </div>
                  </div>
                  {org.description.text && (
                    <p className="consult-bio">{org.description.text}</p>
                  )}
                  {org.services_offered.length > 0 && (
                    <div className="consult-lang-list">
                      {org.services_offered.slice(0, 3).map((svc) => (
                        <span key={svc} className="place-badge">
                          {tr.label(svc)}
                        </span>
                      ))}
                    </div>
                  )}
                  {loc && (
                    <p className="consult-meta">
                      <Icon name="pin" />
                      <span>{loc}</span>
                    </p>
                  )}
                </div>
                <Go overlay page="report" id={org.id}>
                  {tr("View profile")}
                </Go>
              </Card>
            );
          })}
        </div>
      )}
    </>
  );
}

const CONSULTATION_SPECIALTIES = [
  "all",
  "legal",
  "therapist",
  "all_round",
  "financial_advisor",
  "relationship_advisor",
  "children_specialist",
  "tfgbv_advisor",
  "medical",
  "social_work",
  "shelter_housing",
  "other",
] as const;

function extractPhoneHref(contact: string | null | undefined): string | null {
  if (!contact) return null;
  const match = contact.match(/\+?[\d][\d\s-]{5,}/u);
  if (!match) return null;
  const normalized = match[0].replace(/[^\d+]/gu, "");
  return normalized.length >= 6 ? `tel:${normalized}` : null;
}

function ConsultationPanel({ id }: { id?: string }) {
  const tr = useUiTranslation();
  const language = useLanguage();
  const router = useRouter();
  const { user } = useAuth();
  const userIsGuest = user?.isGuest ?? false;

  const [professionals, setProfessionals] = useState<PublicProfessionalItem[] | null>(null);
  const [selectedPro, setSelectedPro] = useState<PublicProfessionalItem | null>(null);
  const [profileLoading, setProfileLoading] = useState(Boolean(id));
  const [specialtyFilter, setSpecialtyFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [showHistory, setShowHistory] = useState(false);
  const [savedConversations, setSavedConversations] = useState<ConversationItem[] | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [startingChat, setStartingChat] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiClient.professionals
      .list({ lang: language }, { signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) {
          setProfessionals(res.professionals);
          setError(null);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setProfessionals([]);
          setError(tr("Could not load verified specialists right now."));
        }
      });
    return () => controller.abort();
  }, [language, tr]);

  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    apiClient.professionals
      .get(id, { lang: language })
      .then((res) => {
        if (!cancelled) {
          setSelectedPro(res.professional);
          setProfileLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSelectedPro(null);
          setProfileLoading(false);
          setError(tr("Specialist profile could not be found."));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [id, language, tr]);

  const loadSavedConversations = useCallback(async () => {
    if (userIsGuest) {
      setSavedConversations([]);
      return;
    }
    setHistoryLoading(true);
    setError(null);
    try {
      const res = await apiClient.messages.list();
      setSavedConversations(
        res.conversations.filter(
          (c) =>
            c.conversation_type === "user_to_professional" ||
            Boolean(c.peer.verified_professional_specialty),
        ),
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not load your saved conversations."),
      );
    } finally {
      setHistoryLoading(false);
    }
  }, [tr, userIsGuest]);

  useEffect(() => {
    if (userIsGuest) return;
    let cancelled = false;
    queueMicrotask(() => {
      if (!cancelled) void loadSavedConversations();
    });
    return () => {
      cancelled = true;
    };
  }, [userIsGuest, loadSavedConversations]);

  async function startConsultationChat(pro: PublicProfessionalItem) {
    setStartingChat(true);
    setError(null);
    try {
      const res = await apiClient.messages.start(pro.profile_id);
      router.push(route("conversation", res.conversation.id));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not open conversation with this specialist."),
      );
      setStartingChat(false);
    }
  }

  if (showHistory) {
    return (
      <>
        <div className="consult-header-row">
          <div>
            <h2>{tr("Saved conversations")}</h2>
            <p className="field-hint">
              {tr("Reopen any private conversation you started with a verified specialist.")}
            </p>
          </div>
          <Button
            variant="secondary"
            onClick={() => {
              setShowHistory(false);
              setError(null);
            }}
          >
            {tr("Back to specialists")}
          </Button>
        </div>
        {error && <Alert>{error}</Alert>}
        {userIsGuest ? (
          <Card>
            <p>{tr("Sign in to view and continue your saved specialist conversations.")}</p>
            <div className="action-row">
              <ButtonLink href={`/signin?next=${encodeURIComponent(route("consultation"))}`}>
                {tr("Sign in")}
              </ButtonLink>
            </div>
          </Card>
        ) : historyLoading || savedConversations === null ? (
          <Skeleton label={tr("Loading saved conversations…")} />
        ) : savedConversations.length === 0 ? (
          <Card>
            <Empty>{tr("You have no saved specialist conversations yet.")}</Empty>
            <Button onClick={() => setShowHistory(false)}>
              {tr("Browse specialists")}
            </Button>
          </Card>
        ) : (
          <div className="consult-grid">
            {savedConversations.map((c) => {
              const title = c.peer.display_name || `@${c.peer.pseudonym_handle}`;
              return (
                <Card interactive key={c.id} className="consult-card">
                  <div className="consult-card-top">
                    {c.peer.photo_url && (
                      <Image
                        src={c.peer.photo_url}
                        alt={title}
                        width={60}
                        height={60}
                        unoptimized
                        className="consult-avatar"
                      />
                    )}
                    <div>
                      {c.peer.verified_professional_specialty && (
                        <span className="eyebrow">
                          {tr.label(c.peer.verified_professional_specialty)}
                        </span>
                      )}
                      <h3>{title}</h3>
                    </div>
                  </div>
                  <p className="status-pill">{tr.label(c.status)}</p>
                  <p className="field-hint">
                    {tr("Last updated")}: {new Date(c.updated_at).toLocaleString(tr.locale)}
                  </p>
                  <Go overlay page="conversation" id={c.id}>
                    {tr("Continue conversation")}
                  </Go>
                </Card>
              );
            })}
          </div>
        )}
      </>
    );
  }

  if (id) {
    if (profileLoading) return <Skeleton label={tr("Loading specialist profile…")} />;
    if (!selectedPro) {
      return (
        <Card>
          <Empty>{error || tr("Specialist profile could not be found.")}</Empty>
          <Go page="consultation">{tr("Back to specialists")}</Go>
        </Card>
      );
    }
    const telHref = extractPhoneHref(selectedPro.public_contact);
    return (
      <>
        <div className="consult-header-row">
          <Go page="consultation">{tr("All specialists")}</Go>
          <Button
            variant="secondary"
            onClick={() => {
              setShowHistory(true);
              void loadSavedConversations();
            }}
          >
            {tr("Saved conversations")}
            {savedConversations && savedConversations.length > 0
              ? ` (${savedConversations.length})`
              : ""}
          </Button>
        </div>
        {error && <Alert>{error}</Alert>}
        <Card className="consult-profile-card">
          <div className="consult-profile-hero">
            {selectedPro.photo_url && (
              <Image
                src={selectedPro.photo_url}
                alt={selectedPro.display_name}
                width={96}
                height={96}
                unoptimized
                className="consult-profile-avatar"
              />
            )}
            <div>
              <span className="eyebrow">
                {tr.label(selectedPro.specialty)} · {tr("Verified specialist")}
              </span>
              <h2>{selectedPro.display_name}</h2>
              <p className="field-hint">@{selectedPro.pseudonym_handle}</p>
              {selectedPro.languages.length > 0 && (
                <div className="consult-lang-list">
                  {selectedPro.languages.map((lang) => (
                    <span key={lang} className="place-badge">
                      {lang}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="consult-details-grid">
            <div className="consult-detail-box">
              <h3>{tr("What they do")}</h3>
              <p>{selectedPro.bio_public || tr("Verified specialist offering confidential guidance.")}</p>
            </div>
            <div className="consult-detail-box">
              <h3>{tr("Contact")}</h3>
              <p>{selectedPro.public_contact || tr("Available through private in-app chat.")}</p>
              {telHref && (
                <div className="action-row">
                  <a className="btn-link" href={telHref}>
                    {tr("Call office")}
                  </a>
                </div>
              )}
            </div>
            <div className="consult-detail-box">
              <h3>{tr("Where they can be found")}</h3>
              <p>
                {selectedPro.location_text ||
                  selectedPro.organization_name ||
                  tr("Available privately in Adey consultation chat.")}
              </p>
              {selectedPro.location_text && selectedPro.organization_name && (
                <p className="field-hint">{selectedPro.organization_name}</p>
              )}
            </div>
          </div>

          <div className="action-row">
            {userIsGuest ? (
              <ButtonLink
                href={`/signin?next=${encodeURIComponent(route("consultation", selectedPro.id))}`}
              >
                {tr("Sign in to talk to")} {selectedPro.display_name}
              </ButtonLink>
            ) : (
              <Button
                variant="primary"
                loading={startingChat}
                onClick={() => void startConsultationChat(selectedPro)}
              >
                {tr("Talk to")} {selectedPro.display_name}
              </Button>
            )}
          </div>
        </Card>
      </>
    );
  }

  const needle = search.trim().toLowerCase();
  const visibleSpecialties = CONSULTATION_SPECIALTIES.filter(
    (spec) =>
      spec === "all" ||
      spec === "legal" ||
      spec === "therapist" ||
      spec === "all_round" ||
      spec === "financial_advisor" ||
      spec === "relationship_advisor" ||
      spec === "children_specialist" ||
      spec === "tfgbv_advisor" ||
      (professionals ?? []).some((p) => p.specialty === spec),
  );

  const filtered = (professionals ?? []).filter((pro) => {
    const specMatch =
      specialtyFilter === "all" ||
      pro.specialty === specialtyFilter ||
      (specialtyFilter === "therapist" && pro.specialty === "psychological");
    if (!specMatch) return false;
    if (!needle) return true;
    return [
      pro.display_name,
      pro.pseudonym_handle,
      pro.specialty,
      tr.label(pro.specialty),
      pro.bio_public ?? "",
      pro.location_text ?? "",
      pro.organization_name ?? "",
      pro.languages.join(" "),
    ]
      .join(" ")
      .toLowerCase()
      .includes(needle);
  });

  return (
    <>
      <div className="consult-header-row">
        <div>
          <h2>{tr("Talk with a verified specialist")}</h2>
          <p className="field-hint">
            {tr(
              "Browse specialists on Adey, view their public profile and location, and message them privately at your own pace.",
            )}
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => {
            setShowHistory(true);
            void loadSavedConversations();
          }}
        >
          {tr("Saved conversations")}
          {savedConversations && savedConversations.length > 0
            ? ` (${savedConversations.length})`
            : ""}
        </Button>
      </div>

      {error && <Alert>{error}</Alert>}

      <div className="filter-row">
        <label className="field">
          {tr("Find a specialist")}
          <input
            className="input"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={tr("Search by name, language, topic, or location…")}
          />
        </label>
      </div>

      <div className="reading-topic-chips" role="group" aria-label={tr("Specialties")}>
        {visibleSpecialties.map((spec) => (
          <button
            key={spec}
            type="button"
            aria-pressed={specialtyFilter === spec}
            onClick={() => setSpecialtyFilter(spec)}
          >
            {tr.label(spec)}
          </button>
        ))}
      </div>

      {professionals === null ? (
        <Skeleton label={tr("Loading specialists…")} />
      ) : filtered.length === 0 ? (
        <div className="support-empty-fallback">
          <Empty>{tr("No verified specialists match your filter.")}</Empty>
          {(specialtyFilter !== "all" || search) && (
            <Button
              variant="secondary"
              onClick={() => {
                setSpecialtyFilter("all");
                setSearch("");
              }}
            >
              {tr("Clear filters")}
            </Button>
          )}
        </div>
      ) : (
        <div className="consult-grid">
          {filtered.map((pro) => (
            <Card interactive key={pro.id} className="consult-card">
              <div>
                <div className="consult-card-top">
                  {pro.photo_url && (
                    <Image
                      src={pro.photo_url}
                      alt={pro.display_name}
                      width={60}
                      height={60}
                      unoptimized
                      className="consult-avatar"
                    />
                  )}
                  <div>
                    <span className="eyebrow">
                      {tr.label(pro.specialty)} · {tr("Verified")}
                    </span>
                    <h3>{pro.display_name}</h3>
                  </div>
                </div>
                {pro.bio_public && (
                  <p className="consult-bio">{pro.bio_public}</p>
                )}
                {pro.location_text && (
                  <p className="consult-meta">
                    <Icon name="pin" />
                    <span>{pro.location_text}</span>
                  </p>
                )}
                {pro.public_contact && (
                  <p className="field-hint">{pro.public_contact}</p>
                )}
              </div>
              <Go overlay page="consultation" id={pro.id}>
                {tr("View profile")}
              </Go>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}

type DirectoryKind =
  | "one_stop_centre"
  | "hospital"
  | "clinic"
  | "police"
  | "legal"
  | "psychosocial"
  | "support";

const FILTER_KINDS = [
  "all",
  "one_stop_centre",
  "hospital",
  "clinic",
  "legal",
  "psychosocial",
  "police",
  "support",
] as const;

interface SupportCenterItem {
  id: string;
  name: string;
  kind: DirectoryKind;
  rawCategory: string;
  lat: number | null;
  lng: number | null;
  address: string;
  hours: string;
  phone: string;
  telHref: string | null;
  services: string;
  source: string;
  sourceType: "directory" | "osm";
  verified: boolean;
  confidence: string | null;
  coordinatePrecision: string;
}

function mapDirectoryCategory(category: string): DirectoryKind {
  if (category === "one_stop_centre") return "one_stop_centre";
  if (category === "health") return "hospital";
  if (category === "legal") return "legal";
  if (category === "police") return "police";
  if (category === "psychosocial") return "psychosocial";
  return "support";
}

function formatDirectoryAddress(item: ServiceListingItem): string {
  if (item.address_text?.trim()) return item.address_text.trim();
  return [item.woreda, item.zone, item.city, item.region].filter(Boolean).join(", ");
}

function formatRouteDistance(meters: number, locale: string, tr: ReturnType<typeof useUiTranslation>): string {
  if (meters < 1000) {
    return `${meters.toLocaleString(locale)} ${tr("m")}`;
  }
  return `${(meters / 1000).toLocaleString(locale, { maximumFractionDigits: 1 })} ${tr("km")}`;
}

function formatRouteDuration(seconds: number, locale: string, tr: ReturnType<typeof useUiTranslation>): string {
  const mins = Math.max(1, Math.round(seconds / 60));
  if (mins < 60) {
    return `${mins.toLocaleString(locale)} ${tr("min")}`;
  }
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem > 0
    ? `${hrs.toLocaleString(locale)} ${tr("hr")} ${rem.toLocaleString(locale)} ${tr("min")}`
    : `${hrs.toLocaleString(locale)} ${tr("hr")}`;
}

function sanitizeTel(raw: string | undefined): string | null {
  if (!raw) return null;
  const cleaned = raw.replace(/[^\d+]/g, "");
  return cleaned.length >= 3 ? `tel:${cleaned}` : null;
}

function PlacesDirectory() {
  const tr = useUiTranslation();
  const language = useLanguage();
  const [allowed, setAllowed] = useState(false),
    [directoryItems, setDirectoryItems] = useState<ServiceListingItem[]>([]),
    [directoryLoading, setDirectoryLoading] = useState(true),
    [places, setPlaces] = useState<Place[]>([]),
    [busy, setBusy] = useState(false),
    [locating, setLocating] = useState(false);
  const [error, setError] = useState<string | null>(null),
    [osmNotice, setOsmNotice] = useState<string | null>(null),
    [kind, setKind] = useState<(typeof FILTER_KINDS)[number]>("all"),
    [regionFilter, setRegionFilter] = useState("all"),
    [knownRegions, setKnownRegions] = useState<string[]>([]),
    [selected, setSelected] = useState<string | null>(null);
  const [center, setCenter] = useState({ lat: 9.03, lng: 38.74 }),
    [area, setArea] = useState(center),
    [origin, setOrigin] = useState<Position | null>(null);
  const [fetchedAt, setFetchedAt] = useState<number | null>(null);
  const [routeTargetId, setRouteTargetId] = useState<string | null>(null),
    [routeMode, setRouteMode] = useState<"walking" | "driving">("walking"),
    [routeData, setRouteData] = useState<DirectionsResponse | null>(null),
    [routeBusy, setRouteBusy] = useState(false),
    [routeError, setRouteError] = useState<string | null>(null),
    [routeNeedsLocation, setRouteNeedsLocation] = useState(false);
  const pending = useRef<AbortController | null>(null),
    routeRequest = useRef<AbortController | null>(null),
    queuedRouteTargetId = useRef<string | null>(null),
    generation = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    apiClient.directory
      .list(
        {
          lang: language,
          ...(regionFilter !== "all" ? { region: regionFilter } : {}),
          limit: 200,
        },
        { signal: controller.signal },
      )
      .then((res) => {
        if (!controller.signal.aborted) {
          setDirectoryItems(res.listings);
          if (regionFilter === "all") {
            const regions = Array.from(
              new Set(
                res.listings
                  .map((item) => item.region?.trim())
                  .filter((val): val is string => Boolean(val)),
              ),
            ).sort((a, b) => a.localeCompare(b));
            setKnownRegions(regions);
          }
          setDirectoryLoading(false);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setDirectoryLoading(false);
        }
      });
    return () => controller.abort();
  }, [language, regionFilter]);

  useEffect(
    () => () => {
      ++generation.current;
      pending.current?.abort();
      routeRequest.current?.abort();
    },
    [],
  );

  async function loadDirections(
    from: { lat: number; lng: number },
    target: { id: string; lat: number | null; lng: number | null },
    mode: "walking" | "driving",
  ) {
    if (target.lat === null || target.lng === null) return;
    routeRequest.current?.abort();
    const request = new AbortController();
    routeRequest.current = request;
    setRouteTargetId(target.id);
    setRouteMode(mode);
    setRouteNeedsLocation(false);
    setRouteError(null);
    setRouteBusy(true);
    setAllowed(true);
    try {
      const res = await apiClient.directions.get(
        from,
        { lat: target.lat, lng: target.lng },
        mode,
        { signal: request.signal },
      );
      if (request.signal.aborted) return;
      setRouteData(res);
    } catch (e) {
      if (!request.signal.aborted) {
        setRouteData(null);
        setRouteError(connectionError(e));
      }
    } finally {
      if (!request.signal.aborted) setRouteBusy(false);
    }
  }

  function requestDirections(
    target: SupportCenterItem,
    modeOverride?: "walking" | "driving",
  ) {
    if (target.lat === null || target.lng === null) return;
    const mode = modeOverride ?? routeMode;
    setSelected(target.id);
    setRouteTargetId(target.id);
    setRouteMode(mode);
    if (!origin) {
      queuedRouteTargetId.current = target.id;
      setRouteData(null);
      setRouteError(null);
      setRouteNeedsLocation(true);
      return;
    }
    queuedRouteTargetId.current = null;
    void loadDirections(origin, target, mode);
  }

  function clearDirections() {
    routeRequest.current?.abort();
    queuedRouteTargetId.current = null;
    setRouteTargetId(null);
    setRouteData(null);
    setRouteError(null);
    setRouteNeedsLocation(false);
    setRouteBusy(false);
  }

  async function search(point: { lat: number; lng: number }) {
    pending.current?.abort();
    const request = new AbortController();
    pending.current = request;
    setBusy(true);
    setError(null);
    setOsmNotice(null);
    try {
      const result = await apiClient.places.get(point.lat, point.lng, {
        signal: request.signal,
      });
      if (request.signal.aborted) return;
      setPlaces(result.places);
      setFetchedAt(result.fetchedAt);
    } catch (e) {
      if (!request.signal.aborted) {
        setOsmNotice(connectionError(e));
      }
    } finally {
      if (!request.signal.aborted) setBusy(false);
    }
  }

  function locate() {
    if (!navigator.geolocation) {
      setError("Location is unavailable on this device.");
      return;
    }
    const ticket = ++generation.current;
    setLocating(true);
    setError(null);
    navigator.geolocation.getCurrentPosition(
      (p) => {
        if (ticket !== generation.current) return;
        setLocating(false);
        const point = {
          lat: p.coords.latitude,
          lng: p.coords.longitude,
          accuracy: p.coords.accuracy,
          capturedAt: p.timestamp,
        };
        setOrigin(point);
        setArea(point);
        setRouteNeedsLocation(false);
        const queuedId = queuedRouteTargetId.current;
        const queuedTarget = queuedId
          ? allCenters.find(
              (item) =>
                item.id === queuedId && item.lat !== null && item.lng !== null,
            )
          : null;
        if (queuedTarget) {
          queuedRouteTargetId.current = null;
          setSelected(queuedTarget.id);
          void loadDirections(point, queuedTarget, routeMode);
        } else {
          const closest = [...allCenters]
            .filter((item): item is SupportCenterItem & { lat: number; lng: number } =>
              (kind === "all" || item.kind === kind) &&
              item.lat !== null &&
              item.lng !== null,
            )
            .sort((a, b) => distance(point, a) - distance(point, b))[0];
          if (closest) {
            setSelected(closest.id);
            setCenter({ lat: closest.lat, lng: closest.lng });
          } else {
            setCenter(point);
          }
        }
        if (allowed) {
          void search(point);
        }
      },
      () => {
        if (ticket === generation.current) {
          setLocating(false);
          setError(
            "Location permission was denied or a location could not be found. You can still move the map and search.",
          );
        }
      },
      { timeout: 12000, maximumAge: 10000 },
    );
  }

  const allCenters: SupportCenterItem[] = [
    ...directoryItems.map((item): SupportCenterItem => {
      const mappedKind = mapDirectoryCategory(item.category);
      const phoneStr = item.phone_numbers
        .map((p) => (p.label && p.number ? `${tr(p.label)}: ${p.number}` : p.number || ""))
        .filter(Boolean)
        .join(" · ");
      return {
        id: `dir:${item.id}`,
        name: item.name.text,
        kind: mappedKind,
        rawCategory: item.category,
        lat: item.lat,
        lng: item.lng,
        address: formatDirectoryAddress(item),
        hours: item.operating_hours || "",
        phone: phoneStr,
        telHref: sanitizeTel(item.phone_numbers[0]?.number),
        services: item.services_summary || "",
        source: item.website || "",
        sourceType: "directory",
        verified: item.availability_verified || item.confidence === "HIGH",
        confidence: item.confidence,
        coordinatePrecision: item.coordinate_precision,
      };
    }),
    ...places.map((p): SupportCenterItem => ({
      id: `osm:${p.id}`,
      name: p.name,
      kind: p.kind,
      rawCategory: p.kind,
      lat: p.lat,
      lng: p.lng,
      address: p.address,
      hours: p.hours,
      phone: p.phone,
      telHref: sanitizeTel(p.phone),
      services: "",
      source: p.source,
      sourceType: "osm",
      verified: false,
      confidence: null,
      coordinatePrecision: "exact_facility",
    })),
  ];

  const sortCenters = (list: SupportCenterItem[]) =>
    [...list].sort((a, b) => {
      const aHas = a.lat !== null && a.lng !== null;
      const bHas = b.lat !== null && b.lng !== null;
      if (origin && aHas && bHas) {
        const diff =
          distance(origin, { lat: a.lat!, lng: a.lng! }) -
          distance(origin, { lat: b.lat!, lng: b.lng! });
        if (Math.abs(diff) > 0.05) return diff;
        if (a.sourceType !== b.sourceType) return a.sourceType === "directory" ? -1 : 1;
        return 0;
      }
      if (aHas !== bHas) return aHas ? -1 : 1;
      if (a.sourceType !== b.sourceType) return a.sourceType === "directory" ? -1 : 1;
      return (a.name || "").localeCompare(b.name || "");
    });

  const filtered = sortCenters(
    allCenters.filter((item) => kind === "all" || item.kind === kind),
  );
  const nearestInFilter = origin
    ? (filtered.find((item) => item.lat !== null && item.lng !== null) ?? null)
    : null;
  const nearestOverall = origin
    ? (sortCenters(allCenters).find((item) => item.lat !== null && item.lng !== null) ?? null)
    : null;

  const pins: MapPin[] = filtered.flatMap((p) =>
    p.lat !== null && p.lng !== null
      ? [
          {
            id: p.id,
            lat: p.lat,
            lng: p.lng,
            label: p.name || tr.label(p.kind),
            kind: p.kind,
          },
        ]
      : [],
  );
  if (origin) {
    pins.push({ ...origin, id: "you", kind: "you", label: tr("You") });
  }
  const detail = allCenters.find((p) => p.id === selected) ?? null;

  return (
    <Card className="support-directory">
      <div className="support-card-heading">
        <span className="support-symbol"><Icon name="pin" /></span>
        <h2>{tr("Find support near you")}</h2>
      </div>
      <div className="support-map-actions">
        <label className="field">
          <span className="sr-only">{tr("Filter by region or area")}</span>
          <select
            className="input"
            aria-label={tr("Filter by region or area")}
            value={regionFilter}
            onChange={(e) => {
              setRegionFilter(e.target.value);
              setSelected(null);
            }}
          >
            <option value="all">{tr("All regions & areas")}</option>
            {knownRegions.map((reg) => (
              <option key={reg} value={reg}>
                {reg}
              </option>
            ))}
          </select>
        </label>
        <Button variant="secondary" loading={locating} onClick={locate}>
          <Icon name="locate" />{tr("Use my location")}
        </Button>
        {allowed ? (
          <Button loading={busy} onClick={() => void search(area)}>
            {tr("Search this area")}
          </Button>
        ) : (
          <Button
            onClick={() => {
              setAllowed(true);
              void search(origin || center);
            }}
          >
            <Icon name="pin" />{tr("Load map")}
          </Button>
        )}
      </div>
      {!allowed && (
        <p className="support-privacy-copy">
          {tr(
            "Loading the map shares your IP address and viewed area with OpenStreetMap. Your location stays off until you choose it.",
          )}
        </p>
      )}
      <p className="support-map-hint">
        {origin
          ? tr("Sorted by straight-line distance from your location. Showing the nearest centers regardless of distance.")
          : tr("Showing support centers across Ethiopia. Share your location or load the map to find the closest one.")}
      </p>
      {allowed && (
        <LiveMap
          center={center}
          pins={pins}
          selectedId={selected}
          fitBoundsOnLoad={!origin && !selected}
          routePoints={
            routeData && selected && routeTargetId === selected
              ? routeData.geometry
              : null
          }
          routeDashed={Boolean(routeData?.fallback)}
          onMove={setArea}
          onSelect={(id) => {
            if (id !== "you") {
              setSelected(id);
              if (routeTargetId !== id) clearDirections();
            }
          }}
          legend={[
            "one_stop_centre",
            "hospital",
            "clinic",
            "legal",
            "psychosocial",
            "police",
            "support",
          ]}
        />
      )}
      <fieldset className="support-filters">
        <legend>{tr("Services")}</legend>
        <div>
          {FILTER_KINDS.map((k) => (
            <button
              key={k}
              type="button"
              aria-pressed={kind === k}
              onClick={() => {
                setKind(k);
                setSelected(null);
              }}
            >
              {k !== "all" && (
                <span className="support-filter-icon" style={{ background: mapColors[k] }}>
                  <MapKindIcon kind={k} size={11} />
                </span>
              )}
              {tr.label(k)}
            </button>
          ))}
        </div>
      </fieldset>
      {(busy || directoryLoading) && (
        <div className="support-search-status" role="status">
          <Spinner />{tr("Loading nearby places…")}
        </div>
      )}
      {error && (
        <Alert>
          <p>{tr(error)}</p>
        </Alert>
      )}
      {osmNotice && (
        <Notice>
          {tr("Live OpenStreetMap places could not load; showing Adey support centers.")}{" "}
          <Button variant="quiet" loading={busy} onClick={() => void search(area)}>
            {tr("Try again")}
          </Button>
        </Notice>
      )}
      {origin && (nearestInFilter || nearestOverall) && (
        <section className="nearest-center-banner" aria-label={tr("Nearest support center")}>
          {(() => {
            const nearest = nearestInFilter ?? nearestOverall!;
            const distKm = distance(origin, { lat: nearest.lat!, lng: nearest.lng! });
            return (
              <>
                <div className="support-detail-heading">
                  <span className="eyebrow">{tr("Nearest support center")}</span>
                  <span className="support-distance">
                    {distKm.toLocaleString(tr.locale, { maximumFractionDigits: 1 })} {tr("km")}
                  </span>
                </div>
                <h3>{nearest.name || tr.label(nearest.kind)}</h3>
                <p>
                  {nearest.address ||
                    tr("Location pinned on map (street address not tagged in OpenStreetMap)")}
                </p>
                <div className="action-row">
                  <Button
                    loading={routeBusy && routeTargetId === nearest.id}
                    onClick={() => void requestDirections(nearest)}
                  >
                    <Icon name="arrow" />{tr("Show directions")}
                  </Button>
                  <Button
                    variant="quiet"
                    onClick={() => {
                      setSelected(nearest.id);
                      if (routeTargetId !== nearest.id) clearDirections();
                      setCenter({ lat: nearest.lat!, lng: nearest.lng! });
                    }}
                  >
                    {tr("View details")}
                  </Button>
                </div>
              </>
            );
          })()}
        </section>
      )}
      {detail && (
        <section className="place-detail" aria-label={detail.name || tr.label(detail.kind)}>
          <div className="support-detail-heading">
            <span className="eyebrow">
              {tr.label(detail.rawCategory)} ·{" "}
              {detail.verified ? tr("Verified") : tr("Community-listed")}
            </span>
            <Button
              variant="quiet"
              onClick={() => {
                setSelected(null);
                clearDirections();
              }}
            >
              {tr("Close details")}
            </Button>
          </div>
          <h3>{detail.name || tr.label(detail.kind)}</h3>
          <p>
            {detail.address ||
              (detail.lat !== null && detail.lng !== null
                ? tr("Location pinned on map (street address not tagged in OpenStreetMap)")
                : tr("National / phone support (no walk-in street address)"))}
          </p>
          {detail.services && <p>{detail.services}</p>}
          <p>{detail.hours || tr("Opening hours not listed")}</p>
          {detail.phone && (
            <p>
              {detail.telHref ? (
                <a className="feature-link" href={detail.telHref}>
                  {detail.phone}
                </a>
              ) : (
                detail.phone
              )}
            </p>
          )}
          <div className="action-row">
            {detail.lat !== null && detail.lng !== null && (
              <>
                <Button
                  loading={routeBusy && routeTargetId === detail.id}
                  onClick={() => void requestDirections(detail)}
                >
                  <Icon name="arrow" />{tr("Show directions")}
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => {
                    setAllowed(true);
                    if (routeTargetId === detail.id) clearDirections();
                    setCenter({ lat: detail.lat!, lng: detail.lng! });
                  }}
                >
                  <Icon name="pin" />{tr("Focus on map")}
                </Button>
              </>
            )}
            {detail.sourceType === "directory" && detail.source && (
              <a className="feature-link" href={detail.source} target="_blank" rel="noopener noreferrer">
                {tr("Visit website")}
              </a>
            )}
          </div>
          {routeTargetId === detail.id &&
            (routeNeedsLocation || routeBusy || routeData || routeError) && (
              <div className="directions-panel" aria-live="polite">
                <div className="directions-header">
                  <strong>{tr("In-app directions")}</strong>
                  <div className="directions-modes" role="group" aria-label={tr("Travel mode")}>
                    {(["walking", "driving"] as const).map((m) => (
                      <button
                        key={m}
                        type="button"
                        aria-pressed={routeMode === m}
                        onClick={() => void requestDirections(detail, m)}
                      >
                        {tr(m === "walking" ? "Walking" : "Driving")}
                      </button>
                    ))}
                    <Button variant="quiet" onClick={clearDirections}>
                      {tr("Clear route")}
                    </Button>
                  </div>
                </div>
                {routeNeedsLocation && (
                  <div className="directions-prompt">
                    <p>
                      {tr(
                        "Share your location to draw step-by-step directions inside Adey. Your coordinates stay inside Adey and are never sent to Google Maps or other apps.",
                      )}
                    </p>
                    <Button variant="secondary" loading={locating} onClick={locate}>
                      <Icon name="locate" />{tr("Use my location")}
                    </Button>
                  </div>
                )}
                {routeBusy && (
                  <div className="support-search-status" role="status">
                    <Spinner />{tr("Calculating route inside Adey…")}
                  </div>
                )}
                {routeError && (
                  <Alert>
                    <p>{tr(routeError)}</p>
                  </Alert>
                )}
                {routeData && !routeBusy && (
                  <>
                    <p>
                      <strong>
                        {formatRouteDistance(routeData.distanceMeters, tr.locale, tr)} ·{" "}
                        {formatRouteDuration(routeData.durationSeconds, tr.locale, tr)}
                      </strong>{" "}
                      ({tr(routeData.mode === "walking" ? "on foot" : "by car")})
                    </p>
                    {routeData.fallback && (
                      <p className="field-hint">
                        {tr(
                          "Street-level routing is temporarily unavailable; showing direct path and compass direction inside Adey.",
                        )}
                      </p>
                    )}
                    <ol className="directions-steps">
                      {routeData.steps.map((step, idx) => (
                        <li key={`${idx}-${step.instruction}`}>
                          <div className="directions-step-row">
                            <span>{step.instruction}</span>
                            {step.distanceMeters > 0 && (
                              <span className="directions-step-distance">
                                {formatRouteDistance(step.distanceMeters, tr.locale, tr)}
                              </span>
                            )}
                          </div>
                        </li>
                      ))}
                    </ol>
                  </>
                )}
              </div>
            )}
        </section>
      )}
      <div className="place-list">
        {filtered.map((p, index) => {
          const hasCoords = p.lat !== null && p.lng !== null;
          const isNearest = Boolean(
            origin && hasCoords && nearestInFilter?.id === p.id && index === 0,
          );
          return (
            <button
              key={p.id}
              type="button"
              className={`place-row ${selected === p.id ? "selected" : ""}`}
              aria-pressed={selected === p.id}
              onClick={() => {
                setSelected(p.id);
                if (routeTargetId !== p.id) clearDirections();
                if (hasCoords) setCenter({ lat: p.lat!, lng: p.lng! });
              }}
            >
              <span className="support-place-icon" style={{ background: mapColors[p.kind] }}>
                <MapKindIcon kind={p.kind} size={15} />
              </span>
              <span className="support-place-name">
                <strong>
                  {p.name || tr.label(p.kind)}
                  {isNearest && (
                    <span className="place-badge">{tr("Nearest")}</span>
                  )}
                </strong>
                <small>
                  {tr.label(p.rawCategory)}
                  {p.address ? ` · ${p.address}` : ""}
                </small>
              </span>
              <span className="support-distance">
                {hasCoords
                  ? origin
                    ? `${distance(origin, { lat: p.lat!, lng: p.lng! }).toLocaleString(tr.locale, { maximumFractionDigits: 1 })} ${tr("km")}`
                    : tr("On map")
                  : tr("National / phone")}
              </span>
            </button>
          );
        })}
      </div>
      {!directoryLoading && !busy && !filtered.length && (
        <div className="support-empty-fallback">
          <Empty>
            {tr("No centers match this filter yet.")}
          </Empty>
          {kind !== "all" && (
            <Button
              variant="secondary"
              onClick={() => {
                setKind("all");
                setSelected(null);
              }}
            >
              {tr("Show all categories")}
            </Button>
          )}
        </div>
      )}
      {fetchedAt && (
        <small className="support-updated">
          {tr("Updated")} {new Date(fetchedAt).toLocaleString(tr.locale)} · © OpenStreetMap{" "}
          {tr("contributors")}
        </small>
      )}
      <p className="support-privacy-copy">
        {tr(
          "Directory centers include verified and community-listed services; confirm hours by phone when possible. OpenStreetMap pins are community maintained.",
        )}
      </p>
    </Card>
  );
}

const HELP_CATEGORY_OPTIONS: readonly HelpCategoryOption[] = [
  "physical_violence",
  "sexual_violence",
  "emotional_abuse",
  "economic_abuse",
  "digital_tfgbv",
  "harmful_practices",
  "legal_aid",
  "medical_support",
  "safe_shelter",
  "psychosocial",
  "other",
];

function VerifiedReferrals() {
  const tr = useUiTranslation();
  const language = useLanguage();
  const [listings, setListings] = useState<ServiceListingItem[] | null>(null);
  const [selected, setSelected] = useState<ServiceListingItem | null>(null);
  const [helpCategory, setHelpCategory] = useState<HelpCategoryOption | "">("");
  const [contactInfo, setContactInfo] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState<AssistanceRequestResponse | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiClient.directory
      .list({ acceptsReferrals: true, lang: language }, { signal: controller.signal })
      .then((res) => {
        if (!controller.signal.aborted) {
          setListings(res.listings.filter((item) => item.organization_id));
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setListings([]);
      });
    return () => controller.abort();
  }, [language]);

  async function submitRequest(event: React.FormEvent) {
    event.preventDefault();
    if (!selected?.organization_id) return;
    setSubmitting(true);
    setError(null);
    setSubmitted(null);
    try {
      const res = await apiClient.directory.requestAssistance({
        organizationId: selected.organization_id,
        serviceListingId: selected.id,
        ...(helpCategory ? { helpCategory } : {}),
        contactInfo: contactInfo.trim() || null,
        note: note.trim() || null,
      });
      setSubmitted(res);
      setHelpCategory("");
      setNote("");
      setContactInfo("");
    } catch (e) {
      setError(
        e instanceof ApiError
          ? e.serverMessage || "Assistance request could not be sent."
          : "Assistance request could not be sent.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card className="support-directory">
      <div className="support-card-heading">
        <span className="support-symbol"><Icon name="book" /></span>
        <h2>{tr("Verified support centers & assistance")}</h2>
      </div>
      <p>
        {tr(
          "Verified partner organizations accepting direct assistance requests alongside the OpenStreetMap map above.",
        )}
      </p>
      {error && <Alert>{tr(error)}</Alert>}
      {submitted && (
        <Notice>
          {tr("Assistance request submitted.")} ({submitted.status})
        </Notice>
      )}
      {listings === null ? (
        <Skeleton label={tr("Loading your space…")} />
      ) : listings.length === 0 ? (
        <Empty>{tr("No verified referral centers are currently listed.")}</Empty>
      ) : (
        <div className="place-list">
          {listings.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`place-row ${selected?.id === item.id ? "selected" : ""}`}
              onClick={() => {
                setSelected(item);
                setError(null);
                setSubmitted(null);
              }}
            >
              <span className="support-place-name">
                <strong>{item.name.text}</strong>
                <small>
                  {tr.label(item.category)} · {item.region}
                  {item.operating_hours ? ` · ${item.operating_hours}` : ""}
                </small>
              </span>
              <span className="support-distance">
                {item.availability_verified ? tr("Verified") : tr("Pending")}
              </span>
            </button>
          ))}
        </div>
      )}
      {selected?.organization_id && (
        <form className="feature-form" onSubmit={(e) => void submitRequest(e)}>
          <h3>{selected.name.text}</h3>
          {selected.address_text && <p>{selected.address_text}</p>}
          {selected.phone_numbers.map((p, i) => (
            <p key={i}>
              {p.label ? `${tr(p.label)}: ` : ""}
              {p.number}
            </p>
          ))}
          <label className="field">
            {tr("Type of support needed (optional)")}
            <select
              className="input"
              value={helpCategory}
              onChange={(e) => setHelpCategory(e.target.value as HelpCategoryOption | "")}
            >
              <option value="">{tr("Prefer not to specify")}</option>
              {HELP_CATEGORY_OPTIONS.map((cat) => (
                <option key={cat} value={cat}>
                  {tr.label(cat)}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            {tr("Safe contact info (phone or how to reach you, optional)")}
            <input
              className="input"
              type="text"
              maxLength={200}
              value={contactInfo}
              onChange={(e) => setContactInfo(e.target.value)}
              placeholder="+2519…"
            />
          </label>
          <label className="field">
            {tr("Brief note (optional)")}
            <textarea
              className="input"
              rows={3}
              maxLength={1500}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          <Button type="submit" loading={submitting}>
            {tr("Request assistance")}
          </Button>
        </form>
      )}
    </Card>
  );
}

function FamilyLocations() {
  const tr = useUiTranslation();
  const { user } = useAuth();
  const userIsGuest = user?.isGuest ?? false;

  const [contacts, setContacts] = useState<TrustedContactItem[] | null>(null);
  const [activeShares, setActiveShares] = useState<LocationShareItem[]>([]);
  const [incomingShares, setIncomingShares] = useState<LocationShareItem[]>([]);
  const [selectedContactIds, setSelectedContactIds] = useState<string[]>([]);
  const [durationMinutes, setDurationMinutes] = useState(15);
  const [precision, setPrecision] = useState<"approximate" | "exact">("approximate");
  const [needsConsent, setNeedsConsent] = useState(false);

  const [sharing, setSharing] = useState(false);
  const [starting, setStarting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deviceError, setDeviceError] = useState<string | null>(null);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);

  const watch = useRef<number | null>(null);
  const timeout = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pulse = useRef<ReturnType<typeof setInterval> | null>(null);
  const generation = useRef(0);
  const activeSessionId = useRef<string | null>(null);
  const lastSent = useRef(0);
  const pending = useRef(false);

  const loadData = useCallback(
    async (signal?: AbortSignal) => {
      if (userIsGuest) {
        setContacts([]);
        setActiveShares([]);
        setIncomingShares([]);
        return;
      }
      try {
        const [contactRes, locationRes] = await Promise.all([
          apiClient.contacts.list({ signal }),
          apiClient.location.list({ signal }),
        ]);
        if (signal?.aborted) return;
        const confirmed = contactRes.contacts.filter((c) => c.status === "confirmed");
        setContacts(confirmed);
        setSelectedContactIds((prev) =>
          prev.length ? prev.filter((id) => confirmed.some((c) => c.id === id)) : confirmed.map((c) => c.id),
        );
        setActiveShares(locationRes.active);
        setIncomingShares(locationRes.incoming);
        setError(null);
      } catch (err) {
        if (signal?.aborted) return;
        setContacts([]);
        setError(
          err instanceof ApiError
            ? tr.label(err.code)
            : tr("Could not reach the server. Please try again."),
        );
      }
    },
    [tr, userIsGuest],
  );

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      void loadData(controller.signal);
    });
    return () => controller.abort();
  }, [loadData]);

  const stop = useCallback(() => {
    ++generation.current;
    activeSessionId.current = null;
    if (watch.current !== null) navigator.geolocation.clearWatch(watch.current);
    watch.current = null;
    if (timeout.current) clearTimeout(timeout.current);
    if (pulse.current) clearInterval(pulse.current);
    setSharing(false);
    setStarting(false);
    if (!userIsGuest) {
      void apiClient.location
        .stopAll()
        .then(() => {
          setActiveShares([]);
        })
        .catch(() => {
          setDeviceError(
            tr("Sharing stopped on this device. Active server sessions will expire automatically."),
          );
        });
    }
  }, [tr, userIsGuest]);

  useEffect(() => {
    const hidden = () => {
      if (document.hidden && activeSessionId.current) stop();
    };
    window.addEventListener("adey:stop-device", stop);
    window.addEventListener("pagehide", stop);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      window.removeEventListener("adey:stop-device", stop);
      window.removeEventListener("pagehide", stop);
      document.removeEventListener("visibilitychange", hidden);
      if (watch.current !== null) navigator.geolocation.clearWatch(watch.current);
      if (timeout.current) clearTimeout(timeout.current);
      if (pulse.current) clearInterval(pulse.current);
    };
  }, [stop]);

  async function grantLocationConsent() {
    setBusy(true);
    setError(null);
    try {
      await apiClient.consents.set("live_location_sharing", true);
      setNeedsConsent(false);
      setStatusNotice(tr("Live location consent saved. You can now start sharing."));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not save consent."));
    } finally {
      setBusy(false);
    }
  }

  async function startSharing() {
    if (selectedContactIds.length === 0) {
      setError(tr("Select at least one trusted contact to share with."));
      return;
    }
    if (!navigator.geolocation) {
      setDeviceError(tr("Location is unavailable on this device."));
      return;
    }
    const ticket = ++generation.current;
    setStarting(true);
    setDeviceError(null);
    setError(null);
    setStatusNotice(null);

    let createdShare: LocationShareItem;
    try {
      const res = await apiClient.location.start({
        purpose: "trusted_contact",
        durationMinutes,
        recipientContactIds: selectedContactIds,
      });
      createdShare = res.share;
      setActiveShares((prev) => [createdShare, ...prev.filter((s) => s.id !== createdShare.id)]);
    } catch (err) {
      setStarting(false);
      if (err instanceof ApiError && err.code === "consent_required") {
        setNeedsConsent(true);
      } else {
        setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not start location share."));
      }
      return;
    }

    if (ticket !== generation.current || document.hidden) {
      setStarting(false);
      stop();
      return;
    }

    activeSessionId.current = createdShare.id;

    const publish = async (p: GeolocationPosition) => {
      const sessionId = activeSessionId.current;
      if (
        !sessionId ||
        ticket !== generation.current ||
        document.hidden ||
        pending.current ||
        Date.now() - lastSent.current < 4000
      ) {
        return;
      }
      const quantize = (coord: number) =>
        precision === "approximate" ? Math.round(coord * 333) / 333 : coord;
      const position: Position = {
        lat: quantize(p.coords.latitude),
        lng: quantize(p.coords.longitude),
        accuracy: p.coords.accuracy,
        capturedAt: Math.round(p.timestamp),
      };
      pending.current = true;
      lastSent.current = Date.now();
      try {
        const res = await apiClient.location.ping(sessionId, position.lat, position.lng);
        if (ticket === generation.current) {
          setSharing(true);
          setStarting(false);
          setActiveShares((prev) =>
            prev.map((item) => (item.id === sessionId ? res.share : item)),
          );
        }
      } catch (err) {
        if (ticket === generation.current) {
          stop();
          setDeviceError(err instanceof ApiError ? tr.label(err.code) : tr("Location ping failed."));
        }
      } finally {
        pending.current = false;
      }
    };

    const denied = () => {
      if (ticket === generation.current) {
        stop();
        setDeviceError(
          tr("Location permission was denied or a location could not be found."),
        );
      }
    };

    const highAccuracy = precision === "exact";
    watch.current = navigator.geolocation.watchPosition(
      (p) => void publish(p),
      denied,
      { enableHighAccuracy: highAccuracy, maximumAge: 5000, timeout: 15_000 },
    );
    pulse.current = setInterval(
      () =>
        navigator.geolocation.getCurrentPosition(
          (p) => void publish(p),
          denied,
          { enableHighAccuracy: highAccuracy, maximumAge: 5000, timeout: 12_000 },
        ),
      15_000,
    );
    timeout.current = setTimeout(stop, durationMinutes * 60_000);
  }

  async function stopSingleShare(sessionId: string) {
    setBusy(true);
    try {
      await apiClient.location.stop(sessionId);
      if (activeSessionId.current === sessionId) {
        stop();
      } else {
        setActiveShares((prev) => prev.filter((item) => item.id !== sessionId));
      }
      setStatusNotice(tr("Location sharing stopped."));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not stop sharing."));
    } finally {
      setBusy(false);
    }
  }

  if (userIsGuest) {
    return (
      <Card>
        <h2>{tr("Trusted people location sharing")}</h2>
        <Notice>
          {tr("Sign in with an Adey account to share your live location with confirmed trusted contacts.")}
        </Notice>
        <Link className="btn-primary" href="/signin?next=/dashboard/family">
          {tr("Sign in")}
        </Link>
      </Card>
    );
  }

  const loading = contacts === null && !error;
  if (loading) return <Skeleton label={tr("Loading trusted location sharing…")} />;

  return (
    <>
      {error && <Alert>{error}</Alert>}
      {deviceError && <Alert>{deviceError}</Alert>}
      {statusNotice && (
        <p className="status-pill" role="status">
          {statusNotice}
        </p>
      )}
      {needsConsent && (
        <Card>
          <h2>{tr("Consent required")}</h2>
          <p>{tr("Allow temporary live location sharing before starting a session.")}</p>
          <Button variant="primary" loading={busy} onClick={() => void grantLocationConsent()}>
            {tr("Allow live location sharing")}
          </Button>
        </Card>
      )}

      {(sharing || starting || activeShares.length > 0) && (
        <Card className="sharing-active">
          <strong>
            {starting
              ? tr("Waiting for your location…")
              : tr("Live location sharing is active")}
          </strong>
          {activeShares.map((share) => (
            <div key={share.id} className="action-row">
              <span className="field-hint">
                {tr.label(share.purpose)} · {tr("Sharing until")}{" "}
                {new Date(share.expires_at).toLocaleTimeString(tr.locale)}
              </span>
              <Button
                variant="quiet"
                disabled={busy}
                onClick={() => void stopSingleShare(share.id)}
              >
                {tr("Stop")}
              </Button>
            </div>
          ))}
          <Button
            variant="secondary"
            onClick={() => {
              stop();
              void loadData();
            }}
          >
            {tr("Stop all sharing")}
          </Button>
        </Card>
      )}

      <Card>
        <h2>{tr("Start time-boxed location share")}</h2>
        {!contacts?.length ? (
          <Empty>
            {tr("Add and confirm at least one trusted contact first.")}{" "}
            <Go page="contacts">{tr("Manage trusted contacts")}</Go>
          </Empty>
        ) : (
          <form
            className="feature-form"
            onSubmit={(e) => {
              e.preventDefault();
              void startSharing();
            }}
          >
            <p className="field-hint">{tr("Select confirmed contacts to share with:")}</p>
            <div className="trusted-contact-grid" role="group" aria-label={tr("Confirmed trusted contacts")}>
              {contacts.map((c) => {
                const isSelected = selectedContactIds.includes(c.id);
                return (
                  <label
                    key={c.id}
                    className={`trusted-contact-card ${isSelected ? "checked" : ""}`}
                  >
                    <span className="trusted-contact-avatar">
                      <Icon name="people" />
                    </span>
                    <span className="trusted-contact-info">
                      <strong>{c.display_name}</strong>
                      <small>
                        {c.relationship_label
                          ? `${c.relationship_label} · ${tr.label(c.contact_channel)}`
                          : tr.label(c.contact_channel)}
                      </small>
                    </span>
                    <input
                      type="checkbox"
                      className="trusted-contact-check"
                      checked={isSelected}
                      onChange={(e) => {
                        setError(null);
                        setSelectedContactIds((prev) =>
                          e.target.checked
                            ? [...prev, c.id]
                            : prev.filter((id) => id !== c.id),
                        );
                      }}
                    />
                  </label>
                );
              })}
            </div>
            <label className="field">
              {tr("Share duration")}
              <select
                className="input"
                value={durationMinutes}
                onChange={(e) => setDurationMinutes(Number(e.target.value))}
              >
                <option value={15}>15 {tr("minutes")}</option>
                <option value={30}>30 {tr("minutes")}</option>
                <option value={60}>60 {tr("minutes")}</option>
              </select>
            </label>
            <label className="field">
              {tr("Location precision")}
              <select
                className="input"
                value={precision}
                onChange={(e) =>
                  setPrecision(e.target.value === "exact" ? "exact" : "approximate")
                }
              >
                <option value="approximate">{tr("Approximate area (~300m)")}</option>
                <option value="exact">{tr("Exact GPS")}</option>
              </select>
            </label>
            <label className="check-label">
              <input type="checkbox" required disabled={starting || busy} />
              {tr("I agree to share my live location for this selected time window.")}
            </label>
            <div className="action-row">
              <Button type="submit" loading={starting || busy}>
                {tr("Share my location")}
              </Button>
              <Button variant="quiet" onClick={() => void loadData()}>
                {tr("Refresh")}
              </Button>
            </div>
          </form>
        )}
      </Card>

      {incomingShares.map((s) => (
        <Card key={s.id} className="support-person">
          <div className="support-card-heading">
            <span className="support-symbol">
              <Icon name="people" />
            </span>
            <h2>{s.owner_pseudonym ?? tr("Trusted person")}</h2>
          </div>
          <p className="field-hint">
            {tr.label(s.purpose)} ·{" "}
            {s.last_ping_at
              ? `${tr("Last location update")} · ${new Date(s.last_ping_at).toLocaleTimeString(tr.locale)}${s.is_stale ? ` (${tr("stale")})` : ""}`
              : tr("Waiting for initial GPS ping")}
          </p>
        </Card>
      ))}

      <Notice>
        {tr(
          "Quick exit and hiding this page immediately stop foreground location broadcasting. Active server sessions automatically expire at the end of the selected duration.",
        )}
      </Notice>
    </>
  );
}

function WalkingBuddyPanel() {
  const tr = useUiTranslation();
  const router = useRouter();
  const { user, refresh } = useAuth();
  const userIsGuest = user?.isGuest ?? false;
  const userVerified = user?.isFaydaVerified ?? false;
  const pledgeAccepted = Boolean(user?.safetyPledgeAcceptedAt);

  const [requests, setRequests] = useState<WalkingBuddyRequestItem[]>([]);
  const [matches, setMatches] = useState<WalkingBuddyMatchItem[]>([]);
  const [candidatesByRequest, setCandidatesByRequest] = useState<
    Record<string, WalkingBuddyRequestItem[]>
  >({});
  const [walkDate, setWalkDate] = useState("");
  const [startTime, setStartTime] = useState("09:00");
  const [endTime, setEndTime] = useState("10:00");
  const [consentModal, setConsentModal] = useState<
    | { mode: "propose"; myRequestId: string; candidate: WalkingBuddyRequestItem }
    | { mode: "accept"; match: WalkingBuddyMatchItem }
    | null
  >(null);
  const [eligibilityError, setEligibilityError] = useState<string | null>(null);
  const [eligibilityMessage, setEligibilityMessage] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [startingChatId, setStartingChatId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      if (controller.signal.aborted) return;
      const now = new Date();
      const plus15 = new Date(now.getTime() + 15 * 60_000);
      const plus75 = new Date(now.getTime() + 75 * 60_000);
      const pad = (n: number) => String(n).padStart(2, "0");
      setWalkDate(
        `${plus15.getFullYear()}-${pad(plus15.getMonth() + 1)}-${pad(plus15.getDate())}`,
      );
      setStartTime(`${pad(plus15.getHours())}:${pad(plus15.getMinutes())}`);
      setEndTime(`${pad(plus75.getHours())}:${pad(plus75.getMinutes())}`);
    });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!consentModal) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) setConsentModal(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [consentModal, busy]);

  const loadBuddy = useCallback(
    async (signal?: AbortSignal, showCheckResult = false) => {
      if (userIsGuest) {
        setLoaded(true);
        return;
      }
      if (showCheckResult) {
        setBusy(true);
        setError(null);
        setNotice(null);
        await refresh().catch(() => {});
      }
      try {
        const res = await apiClient.walkingBuddy.list({ signal });
        if (signal?.aborted) return;
        setRequests(res.requests);
        setMatches(res.matches);
        setEligibilityError(null);
        setEligibilityMessage(null);
        setError(null);
        setLoaded(true);
        if (showCheckResult) {
          setNotice(tr("Walking Buddy eligibility confirmed."));
        }
      } catch (err) {
        if (signal?.aborted) return;
        setLoaded(true);
        if (
          err instanceof ApiError &&
          [
            "fayda_eligibility_required",
            "restricted_feature_requires_verification",
            "safety_pledge_required",
            "trusted_contact_required",
            "forbidden",
          ].includes(err.code)
        ) {
          const msg = tr.apiError(err, err.code);
          setEligibilityError(err.code);
          setEligibilityMessage(msg);
          if (showCheckResult) {
            setError(msg);
          }
          return;
        }
        setError(
          err instanceof ApiError
            ? tr.apiError(err, err.code)
            : tr("Could not load Walking Buddy right now."),
        );
      } finally {
        if (showCheckResult && !signal?.aborted) {
          setBusy(false);
        }
      }
    },
    [refresh, tr, userIsGuest],
  );

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      void loadBuddy(controller.signal);
    });
    return () => controller.abort();
  }, [loadBuddy]);

  async function acceptPledge() {
    setBusy(true);
    setError(null);
    try {
      await apiClient.auth.acceptSafetyPledge();
      await refresh();
      setNotice(tr("Safety pledge accepted."));
      await loadBuddy();
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not save pledge."));
    } finally {
      setBusy(false);
    }
  }

  async function createBuddyRequest(form: HTMLFormElement) {
    const fd = new FormData(form);
    const originArea = value(fd, "originArea");
    const destinationArea = value(fd, "destinationArea");
    const details = value(fd, "details");

    if (!walkDate || !startTime || !endTime) {
      setError(tr("Please choose a walk date, start time, and end time."));
      return;
    }

    const startDateObj = new Date(`${walkDate}T${startTime}`);
    const endDateObj = new Date(`${walkDate}T${endTime}`);
    if (Number.isNaN(startDateObj.getTime()) || Number.isNaN(endDateObj.getTime())) {
      setError(tr("Please enter a valid date and time."));
      return;
    }
    if (endDateObj <= startDateObj) {
      setError(tr("End time must be after start time."));
      return;
    }

    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.walkingBuddy.createRequest({
        originArea,
        destinationArea,
        departureWindowStart: startDateObj.toISOString(),
        departureWindowEnd: endDateObj.toISOString(),
        ...(details ? { details } : {}),
      });
      setRequests((prev) => [res.request, ...prev]);
      form.reset();
      setNotice(tr("Walk request posted. You can search for matching walkers below."));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not post request."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function findCandidates(requestId: string) {
    setBusy(true);
    setError(null);
    try {
      const res = await apiClient.walkingBuddy.candidates(requestId);
      setCandidatesByRequest((prev) => ({ ...prev, [requestId]: res.candidates }));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Could not load candidates."));
    } finally {
      setBusy(false);
    }
  }

  async function confirmSafetyPopup() {
    if (!consentModal) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      if (consentModal.mode === "propose") {
        const res = await apiClient.walkingBuddy.proposeMatch(
          consentModal.myRequestId,
          consentModal.candidate.id,
        );
        setMatches((prev) => [res.match, ...prev.filter((m) => m.id !== res.match.id)]);
        setNotice(
          tr("Match request sent. Wait for the other walker to confirm the safety rules."),
        );
      } else {
        const res = await apiClient.walkingBuddy.consent(consentModal.match.id);
        setMatches((prev) =>
          prev.map((item) => (item.id === consentModal.match.id ? res.match : item)),
        );
        setNotice(
          tr("Walk confirmed! You can now chat privately and coordinate where to meet."),
        );
      }
      setConsentModal(null);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not update match."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function cancelBuddyMatch(matchId: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.walkingBuddy.cancel(matchId);
      setMatches((prev) => prev.map((item) => (item.id === matchId ? res.match : item)));
      setNotice(tr("Walk request cancelled."));
    } catch (err) {
      setError(err instanceof ApiError ? tr.label(err.code) : tr("Action failed."));
    } finally {
      setBusy(false);
    }
  }

  async function openBuddyChat(m: WalkingBuddyMatchItem) {
    setStartingChatId(m.id);
    setError(null);
    try {
      const res = await apiClient.messages.start(m.partner.profile_id);
      router.push(route("conversation", res.conversation.id));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not open private chat."),
      );
      setStartingChatId(null);
    }
  }

  function formatWalkWindow(startIso: string, endIso: string) {
    const start = new Date(startIso);
    const end = new Date(endIso);
    const datePart = start.toLocaleDateString(tr.locale, {
      weekday: "short",
      month: "short",
      day: "numeric",
    });
    const startTimePart = start.toLocaleTimeString(tr.locale, {
      hour: "numeric",
      minute: "2-digit",
    });
    const endTimePart = end.toLocaleTimeString(tr.locale, {
      hour: "numeric",
      minute: "2-digit",
    });
    return `${datePart} · ${startTimePart} – ${endTimePart}`;
  }

  if (userIsGuest) {
    return (
      <Card>
        <div className="support-card-heading">
          <span className="support-symbol">
            <Icon name="people" />
          </span>
          <h2>{tr("Walking Buddy")}</h2>
        </div>
        <Notice>
          {tr("Sign in to find a verified walking companion along public routes.")}
        </Notice>
        <ButtonLink href="/signin?next=/dashboard/buddy">
          {tr("Sign in")}
        </ButtonLink>
      </Card>
    );
  }

  const pendingMatches = matches.filter((m) => m.status === "proposed");
  const confirmedMatches = matches.filter((m) => m.status === "active");

  return (
    <div className="buddy-layout">
      <Card>
        <div className="support-card-heading">
          <span className="support-symbol">
            <Icon name="people" />
          </span>
          <h2>{tr("Walking Buddy")}</h2>
        </div>
        <Notice>
          {tr(
            "Share only public landmarks until both walkers review safety rules and confirm. Usernames stay private until both confirm.",
          )}
        </Notice>
        {error && <Alert>{error}</Alert>}
        {notice && (
          <p className="status-pill" role="status">
            {notice}
          </p>
        )}

        {!loaded ? (
          <Skeleton />
        ) : eligibilityError ? (
          <div className="feature-form">
            <h3>{tr("Complete safety requirements to use Walking Buddy")}</h3>
            {eligibilityMessage && !error && <Alert>{eligibilityMessage}</Alert>}
            <p className="field-hint">
              1. {tr("Verified member badge (Fayda verification)")}:{" "}
              {userVerified ? tr("Complete") : tr("Required")}
            </p>
            <p className="field-hint">
              2. {tr("Community safety pledge")}:{" "}
              {pledgeAccepted ? tr("Accepted") : tr("Required")}
            </p>
            <p className="field-hint">
              3. {tr("At least one confirmed trusted contact")}:{" "}
              <Go page="contacts">{tr("Manage trusted contacts")}</Go>
            </p>
            <div className="action-row">
              {!pledgeAccepted && (
                <Button variant="primary" loading={busy} onClick={() => void acceptPledge()}>
                  {tr("Accept safety pledge")}
                </Button>
              )}
              <Go page="verification">{tr("Verification status")}</Go>
              <Button
                variant="secondary"
                loading={busy}
                onClick={() => void loadBuddy(undefined, true)}
              >
                {tr("Check eligibility again")}
              </Button>
            </div>
          </div>
        ) : (
          <form
            className="feature-form"
            onSubmit={(e) => {
              e.preventDefault();
              void createBuddyRequest(e.currentTarget);
            }}
          >
            <fieldset disabled={busy}>
              <div className="buddy-form-grid">
                <label className="field">
                  {tr("Starting area (public landmark)")}
                  <input
                    className="input"
                    name="originArea"
                    required
                    minLength={2}
                    maxLength={120}
                    placeholder={tr("e.g., Meskel Square")}
                  />
                </label>
                <label className="field">
                  {tr("Destination area (public landmark)")}
                  <input
                    className="input"
                    name="destinationArea"
                    required
                    minLength={2}
                    maxLength={120}
                    placeholder={tr("e.g., Bole Medhanialem")}
                  />
                </label>
              </div>
              <div className="buddy-time-grid">
                <label className="field">
                  {tr("Walk date")}
                  <input
                    className="input"
                    type="date"
                    name="walkDate"
                    required
                    value={walkDate}
                    onChange={(e) => setWalkDate(e.target.value)}
                  />
                </label>
                <label className="field">
                  {tr("Start time")}
                  <input
                    className="input"
                    type="time"
                    name="startTime"
                    required
                    value={startTime}
                    onChange={(e) => setStartTime(e.target.value)}
                  />
                </label>
                <label className="field">
                  {tr("End time")}
                  <input
                    className="input"
                    type="time"
                    name="endTime"
                    required
                    value={endTime}
                    onChange={(e) => setEndTime(e.target.value)}
                  />
                </label>
              </div>
              <label className="field">
                {tr("Details about the walk (optional)")}
                <textarea
                  className="input"
                  name="details"
                  rows={2}
                  maxLength={500}
                  placeholder={tr(
                    "e.g., Meeting by the main entrance, comfortable walking pace (avoid phone numbers or home addresses).",
                  )}
                />
              </label>
              <Button type="submit" loading={busy}>
                {tr("Post walk request")}
              </Button>
            </fieldset>
          </form>
        )}
      </Card>

      {loaded && !eligibilityError && requests.length > 0 && (
        <Card>
          <div className="support-card-heading">
            <span className="support-symbol">
              <Icon name="pin" />
            </span>
            <h2>{tr("Your walk requests & matching walkers")}</h2>
          </div>
          <div className="buddy-cards-list">
            {requests.map((req) => {
              const candidates = candidatesByRequest[req.id];
              return (
                <div key={req.id} className="buddy-card">
                  <div className="buddy-card-head">
                    <div>
                      <h3>
                        {req.origin_area} → {req.destination_area}
                      </h3>
                      <p className="field-hint">
                        {formatWalkWindow(req.departure_window_start, req.departure_window_end)}
                      </p>
                    </div>
                    <span className="status-pill">{tr.label(req.status)}</span>
                  </div>
                  {req.details && <p className="buddy-details">{req.details}</p>}
                  {req.status === "open" && (
                    <div className="action-row">
                      <Button
                        variant="secondary"
                        disabled={busy}
                        onClick={() => void findCandidates(req.id)}
                      >
                        {tr("Find matching walkers")}
                      </Button>
                    </div>
                  )}
                  {candidates && (
                    <div className="buddy-candidates">
                      {candidates.length === 0 ? (
                        <p className="field-hint">
                          {tr("No matching walk requests on this route and time right now.")}
                        </p>
                      ) : (
                        candidates.map((cand) => (
                          <div key={cand.id} className="buddy-candidate-card">
                            <div>
                              <span className="eyebrow">{tr("Verified walker")}</span>
                              <strong>
                                {cand.origin_area} → {cand.destination_area}
                              </strong>
                              <p className="field-hint">
                                {formatWalkWindow(
                                  cand.departure_window_start,
                                  cand.departure_window_end,
                                )}
                              </p>
                              {cand.details && <p className="buddy-details">{cand.details}</p>}
                            </div>
                            <Button
                              variant="primary"
                              disabled={busy}
                              onClick={() =>
                                setConsentModal({
                                  mode: "propose",
                                  myRequestId: req.id,
                                  candidate: cand,
                                })
                              }
                            >
                              {tr("Propose match")}
                            </Button>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {loaded && !eligibilityError && pendingMatches.length > 0 && (
        <Card>
          <h2>{tr("Pending walk requests")}</h2>
          <p className="field-hint">
            {tr("Requests stay pending until both walkers review the safety rules and confirm.")}
          </p>
          <div className="buddy-cards-list">
            {pendingMatches.map((m) => (
              <div key={m.id} className="buddy-card">
                <div className="buddy-card-head">
                  <div>
                    <h3>
                      {m.origin_area} → {m.destination_area}
                    </h3>
                    <p className="field-hint">
                      {formatWalkWindow(m.departure_window_start, m.departure_window_end)}
                    </p>
                  </div>
                  <span className="status-pill">
                    {m.my_consented
                      ? tr("Waiting for partner confirmation")
                      : tr("Incoming invitation")}
                  </span>
                </div>
                {m.details && <p className="buddy-details">{m.details}</p>}
                <p className="field-hint">
                  {m.my_consented
                    ? tr(
                        "You accepted the safety guidelines. Usernames reveal automatically once the other walker confirms.",
                      )
                    : tr("Review the safety guidelines before accepting this walk.")}
                </p>
                <div className="action-row">
                  {!m.my_consented && (
                    <Button
                      variant="primary"
                      disabled={busy}
                      onClick={() => setConsentModal({ mode: "accept", match: m })}
                    >
                      {tr("Review & accept walk")}
                    </Button>
                  )}
                  <Button
                    variant="quiet"
                    disabled={busy}
                    onClick={() => void cancelBuddyMatch(m.id)}
                  >
                    {m.my_consented ? tr("Cancel request") : tr("Decline")}
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {loaded && !eligibilityError && confirmedMatches.length > 0 && (
        <Card className="buddy-confirmed-section">
          <h2>{tr("Confirmed walks")}</h2>
          <p className="field-hint">
            {tr(
              "Both walkers confirmed safety guidelines. Chat privately to coordinate what you are wearing and your exact public landmark.",
            )}
          </p>
          <div className="buddy-cards-list">
            {confirmedMatches.map((m) => (
              <div key={m.id} className="buddy-confirmed-card">
                <div className="buddy-card-head">
                  <div>
                    <span className="eyebrow">{tr("Walk confirmed")}</span>
                    <h3>
                      {m.origin_area} → {m.destination_area}
                    </h3>
                    <p className="field-hint">
                      {formatWalkWindow(m.departure_window_start, m.departure_window_end)}
                    </p>
                  </div>
                  <span className="place-badge">
                    {tr("You")} (@{user?.pseudonymHandle}) & @{m.partner.pseudonym_handle}
                  </span>
                </div>
                {m.details && <p className="buddy-details">{m.details}</p>}
                <div className="action-row">
                  <Button
                    variant="primary"
                    loading={startingChatId === m.id}
                    disabled={busy || startingChatId !== null}
                    onClick={() => void openBuddyChat(m)}
                  >
                    {tr("Private chat with")} @{m.partner.pseudonym_handle}
                  </Button>
                  <ButtonLink href={route("family")} variant="secondary">
                    {tr("Share location with contacts during walk (recommended)")}
                  </ButtonLink>
                  <Button
                    variant="quiet"
                    disabled={busy}
                    onClick={() => void cancelBuddyMatch(m.id)}
                  >
                    {tr("Cancel walk")}
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {consentModal && (
        <div
          className="buddy-modal-backdrop"
          onClick={() => {
            if (!busy) setConsentModal(null);
          }}
        >
          <div
            className="buddy-modal card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="buddy-safety-title"
            onClick={(e) => e.stopPropagation()}
          >
            <span className="eyebrow">{tr("Safety & consent guidelines")}</span>
            <h2 id="buddy-safety-title">
              {consentModal.mode === "propose"
                ? tr("Review safety rules before proposing a walk")
                : tr("Review safety rules before accepting this walk")}
            </h2>
            <p className="field-hint">
              {consentModal.mode === "propose"
                ? `${consentModal.candidate.origin_area} → ${consentModal.candidate.destination_area} · ${formatWalkWindow(consentModal.candidate.departure_window_start, consentModal.candidate.departure_window_end)}`
                : `${consentModal.match.origin_area} → ${consentModal.match.destination_area} · ${formatWalkWindow(consentModal.match.departure_window_start, consentModal.match.departure_window_end)}`}
            </p>
            <ul className="buddy-rules-list">
              <li>
                <strong>{tr("Meet in bright, busy public places")}:</strong>{" "}
                {tr("Choose an open landmark or main street intersection, never a private residence.")}
              </li>
              <li>
                <strong>{tr("Keep contact info private")}:</strong>{" "}
                {tr("Do not share personal phone numbers, home addresses, or social profiles with strangers.")}
              </li>
              <li>
                <strong>{tr("Find each other by what you wear")}:</strong>{" "}
                {tr("After both confirm, use Adey private chat to describe what you are wearing or carrying.")}
              </li>
              <li>
                <strong>{tr("Let someone you trust know")}:</strong>{" "}
                {tr("Share your live walk location with your trusted contacts during the walk.")}
              </li>
              <li>
                <strong>{tr("Cancel anytime")}:</strong>{" "}
                {tr("You can cancel a pending request or leave a walk at any moment without pressure.")}
              </li>
            </ul>
            <div className="action-row">
              <Button
                variant="primary"
                loading={busy}
                onClick={() => void confirmSafetyPopup()}
              >
                {consentModal.mode === "propose"
                  ? tr("I agree & send walk request")
                  : tr("I agree & confirm walk")}
              </Button>
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() => setConsentModal(null)}
              >
                {tr("Cancel")}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
