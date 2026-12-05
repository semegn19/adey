"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { useUiTranslation } from "@/context/LocaleContext";
import { ApiError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Icon } from "@/components/ui/icon";
import { Skeleton } from "@/components/ui/skeleton";
import type {
  PublicOrganizationItem,
  ResourceItem,
  ServiceListingItem,
} from "@/types/phase2";
import type { ConversationItem } from "@/types/phase3";
import type {
  InstitutionAssistanceRequestItem,
  InstitutionProfessionalItem,
  InstitutionSummaryItem,
  ListingCategoryOption,
  OrgTypeOption,
  PrivateReviewItem,
  ProSpecialtyOption,
  ResourceCategoryOption,
  VerificationApplicationItem,
} from "@/types/phase5";
import { Empty, Field, Go, Notice, Title, value } from "./shared";

type WorkspaceTab =
  | "requests"
  | "chats"
  | "professionals"
  | "reviews"
  | "guides"
  | "profile";
type RequestFilter = "all" | "submitted" | "acknowledged" | "in_progress" | "closed";

const ORG_TYPES: readonly OrgTypeOption[] = [
  "one_stop_centre",
  "legal_aid",
  "health_facility",
  "shelter",
  "ngo",
  "police_unit",
  "other",
];

const PRO_SPECIALTIES: readonly ProSpecialtyOption[] = [
  "legal",
  "therapist",
  "all_round",
  "financial_advisor",
  "relationship_advisor",
  "children_specialist",
  "tfgbv_advisor",
  "medical",
  "psychological",
  "social_work",
  "shelter_housing",
  "other",
];

const LISTING_CATEGORIES: readonly ListingCategoryOption[] = [
  "one_stop_centre",
  "legal",
  "health",
  "shelter",
  "psychosocial",
  "police",
  "helpline",
  "social",
  "humanitarian",
  "economic",
];

const RESOURCE_CATEGORIES: readonly ResourceCategoryOption[] = [
  "emergency_contact",
  "legal",
  "health",
  "emotional",
  "social",
  "financial",
  "other",
];

const ACCESSIBILITY_OPTIONS = [
  "wheelchair",
  "24_7_intake",
  "private_room",
  "female_clinicians",
  "multilingual",
] as const;

function contactText(info: Record<string, unknown> | undefined, key: string): string | null {
  const raw = info?.[key];
  return typeof raw === "string" && raw.trim() ? raw.trim() : null;
}

export function OrganizationApplicationsCard({
  applications,
  onUploaded,
}: {
  applications: VerificationApplicationItem[];
  onUploaded: (appId: string, updated: VerificationApplicationItem) => void;
}) {
  const tr = useUiTranslation();
  const [evidenceTypes, setEvidenceTypes] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function handleUpload(app: VerificationApplicationItem, form: HTMLFormElement) {
    const fd = new FormData(form);
    const file = fd.get("evidenceFile");
    if (!(file instanceof File) || file.size === 0) {
      setError(tr("Choose a PDF or image file to upload."));
      return;
    }
    const evidenceType = evidenceTypes[app.id]?.trim() || "registration_certificate";
    setBusyId(app.id);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.verification.uploadEvidence(app.id, file, evidenceType);
      onUploaded(app.id, {
        ...app,
        evidence_refs: [...app.evidence_refs, res.evidence],
      });
      form.reset();
      setNotice(tr("Supporting evidence encrypted and attached."));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not upload evidence file."),
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <Card>
      <h2>{tr("Your verification applications")}</h2>
      {error && <Alert>{error}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      {applications.length === 0 ? (
        <Empty>{tr("No verification applications submitted yet.")}</Empty>
      ) : (
        applications.map((app) => {
          const payloadName =
            typeof app.submitted_payload?.name === "string"
              ? app.submitted_payload.name
              : typeof app.submitted_payload?.specialty === "string"
                ? tr.label(app.submitted_payload.specialty)
                : tr.label(app.target_type);
          const payloadRegion =
            typeof app.submitted_payload?.region === "string" ? app.submitted_payload.region : null;
          const canAttach = ["pending", "in_review"].includes(app.status);
          return (
            <div key={app.id} className="reply-item">
              <div className="section-row">
                <div>
                  <span className="eyebrow">
                    {tr.label(app.target_type)} · {tr.label(app.status)}
                  </span>
                  <h3>
                    {payloadName}
                    {payloadRegion ? ` · ${payloadRegion}` : ""}
                  </h3>
                </div>
                <span className="field-hint">
                  {new Date(app.created_at).toLocaleDateString(tr.locale)}
                </span>
              </div>
              {app.decision_notes && (
                <p className="field-hint">
                  {tr("Reviewer notes")}: {app.decision_notes}
                </p>
              )}
              {app.evidence_refs.length > 0 && (
                <div className="consult-lang-list">
                  {app.evidence_refs.map((ev) => (
                    <span key={ev.id} className="place-badge">
                      {ev.original_filename} ({tr.label(ev.evidence_type)})
                    </span>
                  ))}
                </div>
              )}
              {canAttach && (
                <form
                  className="feature-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void handleUpload(app, e.currentTarget);
                  }}
                >
                  <div className="buddy-time-grid">
                    <label className="field">
                      {tr("Document type")}
                      <select
                        className="input"
                        value={evidenceTypes[app.id] ?? "registration_certificate"}
                        onChange={(e) =>
                          setEvidenceTypes((prev) => ({ ...prev, [app.id]: e.target.value }))
                        }
                      >
                        <option value="registration_certificate">
                          {tr("Registration certificate")}
                        </option>
                        <option value="license">{tr("Professional or facility license")}</option>
                        <option value="authorization_letter">
                          {tr("Official authorization letter")}
                        </option>
                        <option value="credential">{tr("Supporting credential")}</option>
                      </select>
                    </label>
                    <label className="field">
                      {tr("Evidence file (PDF, PNG, JPG)")}
                      <input
                        className="input"
                        type="file"
                        name="evidenceFile"
                        accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                        required
                      />
                    </label>
                  </div>
                  <Button type="submit" variant="secondary" loading={busyId === app.id}>
                    {tr("Attach encrypted evidence")}
                  </Button>
                </form>
              )}
            </div>
          );
        })
      )}
    </Card>
  );
}

export function OrganizationApplicationForm({
  onSubmitted,
}: {
  onSubmitted: (app: VerificationApplicationItem) => void;
}) {
  const tr = useUiTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function submitOrg(form: HTMLFormElement) {
    const fd = new FormData(form);
    const phone = value(fd, "publicPhone");
    const email = value(fd, "publicEmail");
    const hours = value(fd, "publicHours");
    const address = value(fd, "publicAddress");
    const publicContactInfo: Record<string, unknown> = {};
    if (phone) publicContactInfo.phone = phone;
    if (email) publicContactInfo.email = email;
    if (hours) publicContactInfo.hours = hours;
    if (address) publicContactInfo.address = address;

    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.verification.applyOrganization({
        name: value(fd, "orgName"),
        orgType: value(fd, "orgType") as OrgTypeOption,
        region: value(fd, "region"),
        zone: value(fd, "zone") || null,
        woreda: value(fd, "woreda") || null,
        publicContactInfo,
        verificationContactNotes: value(fd, "verificationContactNotes"),
      });
      form.reset();
      onSubmitted(res.application);
      setNotice(
        tr("Organization verification application submitted. Attach supporting evidence below for human review."),
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not submit organization application."),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <h2>{tr("Apply to verify an organization")}</h2>
      <p className="field-hint">
        {tr(
          "Register a One-Stop Centre, legal aid clinic, health facility, shelter, NGO, or protection desk for human verification.",
        )}
      </p>
      {error && <Alert>{error}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      <form
        className="feature-form"
        onSubmit={(e) => {
          e.preventDefault();
          void submitOrg(e.currentTarget);
        }}
      >
        <fieldset disabled={busy}>
          <Field name="orgName" label={tr("Organization name")} required maxLength={200} />
          <div className="buddy-time-grid">
            <label className="field">
              {tr("Organization type")}
              <select className="input" name="orgType" defaultValue="one_stop_centre">
                {ORG_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {tr.label(t)}
                  </option>
                ))}
              </select>
            </label>
            <Field name="region" label={tr("Region")} required maxLength={100} />
          </div>
          <div className="buddy-time-grid">
            <Field name="zone" label={tr("Zone / subcity (optional)")} maxLength={100} />
            <Field name="woreda" label={tr("Woreda (optional)")} maxLength={100} />
          </div>
          <div className="buddy-time-grid">
            <Field name="publicPhone" label={tr("Public phone (optional)")} maxLength={64} />
            <Field
              name="publicEmail"
              label={tr("Public intake email (optional)")}
              type="email"
              maxLength={120}
            />
          </div>
          <Field name="publicHours" label={tr("Operating hours (optional)")} maxLength={200} />
          <Field name="publicAddress" label={tr("Public address (optional)")} maxLength={250} />
          <Field
            name="verificationContactNotes"
            label={tr("Verification contact notes (who our human verifier should contact)")}
            type="textarea"
            required
            maxLength={500}
          />
          <Button type="submit" loading={busy}>
            {tr("Submit organization application")}
          </Button>
        </fieldset>
      </form>
    </Card>
  );
}

export function PartnerFeature() {
  const tr = useUiTranslation();
  const { user } = useAuth();
  const userIsGuest = user?.isGuest ?? false;

  const [institutions, setInstitutions] = useState<InstitutionSummaryItem[] | null>(null);
  const [selectedOrgId, setSelectedOrgId] = useState<string>("");
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("requests");

  const [orgProfile, setOrgProfile] = useState<PublicOrganizationItem | null>(null);
  const [requests, setRequests] = useState<InstitutionAssistanceRequestItem[]>([]);
  const [requestFilter, setRequestFilter] = useState<RequestFilter>("all");
  const [reviews, setReviews] = useState<PrivateReviewItem[]>([]);
  const [listings, setListings] = useState<ServiceListingItem[]>([]);
  const [professionals, setProfessionals] = useState<InstitutionProfessionalItem[]>([]);
  const [myResources, setMyResources] = useState<ResourceItem[]>([]);
  const [orgConversations, setOrgConversations] = useState<ConversationItem[]>([]);
  const [myApplications, setMyApplications] = useState<VerificationApplicationItem[]>([]);

  const [replies, setReplies] = useState<Record<string, string>>({});
  const [editingReviewId, setEditingReviewId] = useState<string | null>(null);
  const [listingHours, setListingHours] = useState<Record<string, string>>({});
  const [listingReferrals, setListingReferrals] = useState<Record<string, boolean>>({});
  const [newListingTags, setNewListingTags] = useState<string[]>([]);
  const [showNewListingForm, setShowNewListingForm] = useState(false);
  const [showExtraOrgForm, setShowExtraOrgForm] = useState(false);

  const [proContactMethod, setProContactMethod] = useState<"email" | "phone">("email");
  const [profileAllowsRequests, setProfileAllowsRequests] = useState(true);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadWorkspace = useCallback(
    async (orgId: string, signal?: AbortSignal) => {
      if (!orgId) {
        setRequests([]);
        setReviews([]);
        setListings([]);
        setProfessionals([]);
        setMyResources([]);
        setOrgProfile(null);
        setOrgConversations([]);
        return;
      }
      try {
        const [wsRes, msgRes] = await Promise.all([
          apiClient.institutions.workspace(orgId, { signal }),
          apiClient.messages.list(undefined, { signal }).catch(() => ({
            conversations: [] as ConversationItem[],
            messages: [],
          })),
        ]);
        if (signal?.aborted) return;
        setRequests(wsRes.requests);
        setReviews(wsRes.reviews);
        setOrgProfile(wsRes.organization ?? null);
        if (wsRes.organization) {
          setProfileAllowsRequests(wsRes.organization.allows_assistance_requests);
        }
        setProfessionals(wsRes.professionals ?? []);
        setMyResources(wsRes.myResources ?? []);
        const nextListings = wsRes.listings ?? [];
        setListings((prev) => {
          const pendingLocal = prev.filter(
            (l) =>
              l.organization_id === orgId &&
              l.verification_status !== "approved" &&
              !nextListings.some((n) => n.id === l.id),
          );
          return [...nextListings, ...pendingLocal];
        });
        setListingHours((prev) => {
          const next = { ...prev };
          for (const l of nextListings) {
            next[l.id] = l.operating_hours ?? "";
          }
          return next;
        });
        setListingReferrals((prev) => {
          const next = { ...prev };
          for (const l of nextListings) {
            next[l.id] = l.accepts_referrals;
          }
          return next;
        });
        setOrgConversations(
          msgRes.conversations.filter(
            (c) => c.organization_id === orgId || c.conversation_type === "user_to_organization",
          ),
        );
        setError(null);
      } catch (err) {
        if (signal?.aborted) return;
        setError(
          err instanceof ApiError
            ? tr.apiError(err, err.code)
            : tr("Could not load institutional queue."),
        );
      }
    },
    [tr],
  );

  const loadOrgs = useCallback(
    async (signal?: AbortSignal) => {
      if (userIsGuest) {
        setInstitutions([]);
        return;
      }
      try {
        const [orgsRes, appsRes] = await Promise.all([
          apiClient.institutions.myOrganizations({ signal }),
          apiClient.verification
            .myApplications({ signal })
            .catch(() => ({ applications: [] as VerificationApplicationItem[] })),
        ]);
        if (signal?.aborted) return;
        setInstitutions(orgsRes.institutions);
        setMyApplications(
          appsRes.applications.filter((a) => a.target_type === "organization"),
        );
        const firstId = orgsRes.institutions[0]?.organization_id ?? "";
        setSelectedOrgId((prev) => {
          const resolved =
            prev && orgsRes.institutions.some((i) => i.organization_id === prev) ? prev : firstId;
          if (resolved) void loadWorkspace(resolved, signal);
          return resolved;
        });
      } catch (err) {
        if (signal?.aborted) return;
        setInstitutions([]);
        setError(
          err instanceof ApiError
            ? tr.apiError(err, err.code)
            : tr("Could not load organizations."),
        );
      }
    },
    [loadWorkspace, tr, userIsGuest],
  );

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      void loadOrgs(controller.signal);
    });
    return () => controller.abort();
  }, [loadOrgs]);

  const selectedOrg = institutions?.find((i) => i.organization_id === selectedOrgId) ?? null;
  const isOrgAdmin = selectedOrg?.org_role === "org_admin";

  async function changeStatus(
    requestId: string,
    status: "submitted" | "acknowledged" | "in_progress" | "closed",
  ) {
    if (!selectedOrgId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.institutions.updateRequestStatus(
        selectedOrgId,
        requestId,
        status,
      );
      setRequests((prev) =>
        prev.map((item) => (item.id === requestId ? res.request : item)),
      );
      setNotice(tr("Request status updated."));
    } catch (err) {
      setError(
        err instanceof ApiError ? tr.apiError(err, err.code) : tr("Could not update status."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function sendReviewReply(reviewId: string) {
    if (!selectedOrgId) return;
    const text = replies[reviewId]?.trim();
    if (!text || text.length < 2) {
      setError(tr("Write at least 2 characters for your response."));
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.institutions.replyReview(selectedOrgId, reviewId, text);
      setReviews((prev) =>
        prev.map((item) => (item.id === reviewId ? res.review : item)),
      );
      setReplies((prev) => ({ ...prev, [reviewId]: "" }));
      setEditingReviewId(null);
      setNotice(tr("Institutional response saved."));
    } catch (err) {
      setError(
        err instanceof ApiError ? tr.apiError(err, err.code) : tr("Could not send response."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function registerProfessional(form: HTMLFormElement) {
    if (!selectedOrgId) return;
    const fd = new FormData(form);
    const langs = value(fd, "languages")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.institutions.registerProfessional({
        orgId: selectedOrgId,
        ...(proContactMethod === "email"
          ? { email: value(fd, "email") }
          : { phone: value(fd, "phone") }),
        password: String(fd.get("password") ?? ""),
        displayName: value(fd, "displayName"),
        pseudonymHandle: value(fd, "pseudonymHandle") || null,
        specialty: value(fd, "specialty") as ProSpecialtyOption,
        licenseNumberRef: value(fd, "licenseNumberRef") || null,
        publicContact: value(fd, "publicContact") || null,
        locationText: value(fd, "locationText") || null,
        languages: langs,
        bioPublic: value(fd, "bioPublic") || null,
      });
      setProfessionals((prev) => [res.professional, ...prev]);
      form.reset();
      setNotice(
        tr("Professional registered and verified under your organization. They can sign in immediately."),
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not register professional."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function saveOrgProfile(form: HTMLFormElement) {
    if (!selectedOrgId) return;
    const fd = new FormData(form);
    const phone = value(fd, "publicPhone");
    const email = value(fd, "publicEmail");
    const hours = value(fd, "publicHours");
    const address = value(fd, "publicAddress");
    const publicContactInfo: Record<string, unknown> = {
      ...(orgProfile?.public_contact_info ?? {}),
    };
    if (phone) publicContactInfo.phone = phone;
    else delete publicContactInfo.phone;
    if (email) publicContactInfo.email = email;
    else delete publicContactInfo.email;
    if (hours) publicContactInfo.hours = hours;
    else delete publicContactInfo.hours;
    if (address) publicContactInfo.address = address;
    else delete publicContactInfo.address;

    const services = value(fd, "servicesOffered")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const accTags = value(fd, "accessibilityTags")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.institutions.updateOrgProfile({
        orgId: selectedOrgId,
        name: value(fd, "name"),
        orgType: value(fd, "orgType") as OrgTypeOption,
        region: value(fd, "region"),
        zone: value(fd, "zone") || null,
        woreda: value(fd, "woreda") || null,
        descriptionEn: value(fd, "descriptionEn") || null,
        servicesOffered: services,
        accessibilityTags: accTags,
        publicContactInfo,
        allowsAssistanceRequests: profileAllowsRequests,
      });
      setOrgProfile(res.organization);
      setInstitutions((prev) =>
        prev
          ? prev.map((inst) =>
              inst.organization_id === selectedOrgId
                ? {
                    ...inst,
                    name: res.organization.name,
                    org_type: res.organization.org_type,
                    region: res.organization.region,
                    allows_assistance_requests: res.organization.allows_assistance_requests,
                  }
                : inst,
            )
          : prev,
      );
      setNotice(tr("Organization profile updated."));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not update organization profile."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function saveListingUpdate(listingId: string) {
    if (!selectedOrgId) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.institutions.updateListing({
        orgId: selectedOrgId,
        listingId,
        operatingHours: (listingHours[listingId] ?? "").trim(),
        acceptsReferrals: Boolean(listingReferrals[listingId]),
      });
      setListings((prev) =>
        prev.map((item) => (item.id === listingId ? res.listing : item)),
      );
      setNotice(tr("Service listing details updated."));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not update service listing."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function submitNewListing(form: HTMLFormElement) {
    if (!selectedOrgId) return;
    const fd = new FormData(form);
    const phoneNum = value(fd, "phoneNumber");
    const phoneLbl = value(fd, "phoneLabel") || tr("Intake desk");
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.institutions.submitListing({
        orgId: selectedOrgId,
        name: value(fd, "listingName"),
        category: value(fd, "category") as ListingCategoryOption,
        region: value(fd, "region"),
        zone: value(fd, "zone") || null,
        woreda: value(fd, "woreda") || null,
        addressText: value(fd, "addressText") || null,
        phoneNumbers: phoneNum ? [{ label: phoneLbl, number: phoneNum }] : [],
        operatingHours: value(fd, "operatingHours") || null,
        accessibilityTags: newListingTags,
        sourceProvenance:
          value(fd, "sourceProvenance") || `${selectedOrg?.name ?? "Partner"} official intake`,
      });
      setListings((prev) => [res.listing, ...prev]);
      form.reset();
      setNewListingTags([]);
      setShowNewListingForm(false);
      setNotice(tr("Service listing submitted for human verification before public listing."));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not submit service listing."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function submitNewResource(form: HTMLFormElement) {
    const fd = new FormData(form);
    const rawTags = value(fd, "tags")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiClient.institutions.submitResource({
        category: value(fd, "category") as ResourceCategoryOption,
        title: value(fd, "title"),
        summary: value(fd, "summary"),
        body: value(fd, "body"),
        contactLabel: value(fd, "contactLabel") || null,
        contactNumber: value(fd, "contactNumber") || null,
        externalUrl: value(fd, "externalUrl") || null,
        tags: rawTags,
        sourceProvenance:
          value(fd, "sourceProvenance") || `${selectedOrg?.name ?? "Partner"} verified guide`,
      });
      setMyResources((prev) => [res.resource, ...prev]);
      form.reset();
      setNotice(tr("Resource guide submitted into the human review queue."));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? tr.apiError(err, err.code)
          : tr("Could not submit resource guide."),
      );
    } finally {
      setBusy(false);
    }
  }

  const openRequestsCount = requests.filter((r) => r.status !== "closed").length;
  const filteredRequests =
    requestFilter === "all" ? requests : requests.filter((r) => r.status === requestFilter);
  const listingById = new Map(listings.map((l) => [l.id, l]));
  const avgQuality =
    reviews.length > 0
      ? (reviews.reduce((sum, r) => sum + r.service_quality_score, 0) / reviews.length).toFixed(1)
      : "—";
  const avgAccess =
    reviews.length > 0
      ? (reviews.reduce((sum, r) => sum + r.accessibility_score, 0) / reviews.length).toFixed(1)
      : "—";

  const pendingApp = myApplications.find((a) => ["pending", "in_review"].includes(a.status));

  return (
    <>
      <Title
        title={tr("Institutional workspace")}
        description={tr(
          "Register professionals, manage support requests and feedback, publish guides, and update your organization profile.",
        )}
      />
      <Notice>
        {tr(
          "Only approved partner staff see assistance requests directed to their organization. No private diaries, safety alerts, or circle chats appear here.",
        )}
      </Notice>
      {error && <Alert>{error}</Alert>}
      {notice && (
        <p className="status-pill" role="status">
          {notice}
        </p>
      )}
      {userIsGuest ? (
        <Card>
          <p>{tr("Sign in with an approved institutional account to access this workspace.")}</p>
          <div className="action-row">
            <ButtonLink href="/signin?mode=institution">
              {tr("Sign in as institution")}
            </ButtonLink>
          </div>
        </Card>
      ) : institutions === null ? (
        <Skeleton label={tr("Loading institutional workspace…")} />
      ) : institutions.length === 0 ? (
        <>
          <Card>
            <span className="eyebrow">
              {pendingApp ? tr("Pending verification") : tr("Verification required")}
            </span>
            <h2>
              {pendingApp
                ? tr("Your institution registration is pending human verification")
                : tr("No approved partner organization linked yet")}
            </h2>
            <p className="field-hint">
              {pendingApp
                ? tr(
                    "A human verifier will review your organization details and supporting documents before unlocking the full institutional workspace.",
                  )
                : tr(
                    "Apply below to verify your organization or wait for a human verifier to approve your submitted application.",
                  )}
            </p>
            <div className="action-row">
              <Button variant="secondary" onClick={() => void loadOrgs()}>
                {tr("Refresh status")}
              </Button>
              <Go page="verification">{tr("Open verification center")}</Go>
              {pendingApp && (
                <Button
                  variant="quiet"
                  onClick={() => setShowExtraOrgForm((prev) => !prev)}
                >
                  {showExtraOrgForm
                    ? tr("Hide new application form")
                    : tr("Register another organization")}
                </Button>
              )}
            </div>
          </Card>
          {myApplications.length > 0 && (
            <OrganizationApplicationsCard
              applications={myApplications}
              onUploaded={(appId, updated) =>
                setMyApplications((prev) => prev.map((a) => (a.id === appId ? updated : a)))
              }
            />
          )}
          {(!pendingApp || showExtraOrgForm) && (
            <OrganizationApplicationForm
              onSubmitted={(app) => {
                setMyApplications((prev) => [app, ...prev]);
                setShowExtraOrgForm(false);
              }}
            />
          )}
        </>
      ) : (
        <>
          <Card>
            <div className="section-row">
              <div className="consult-card-top">
                <div className="org-hero-emblem" aria-hidden="true">
                  <Icon name="shield" />
                </div>
                <div>
                  <span className="eyebrow">
                    {tr.label(selectedOrg?.org_type ?? "organization")} ·{" "}
                    {tr.label(selectedOrg?.org_role ?? "org_member")}
                  </span>
                  <h2>{selectedOrg?.name}</h2>
                  <p className="field-hint">
                    {[orgProfile?.zone, selectedOrg?.region].filter(Boolean).join(", ")} ·{" "}
                    {selectedOrg?.allows_assistance_requests
                      ? tr("Accepting online support requests")
                      : tr("Online requests paused")}
                  </p>
                </div>
              </div>
              <div className="action-row">
                <Go page="report" id={selectedOrgId}>
                  {tr("View public profile")}
                </Go>
                <Button
                  variant="secondary"
                  disabled={busy}
                  onClick={() => void loadWorkspace(selectedOrgId)}
                >
                  {tr("Refresh workspace")}
                </Button>
              </div>
            </div>

            {institutions.length > 1 && (
              <label className="field">
                {tr("Partner organization")}
                <select
                  className="input"
                  value={selectedOrgId}
                  onChange={(e) => {
                    const nextId = e.target.value;
                    setSelectedOrgId(nextId);
                    void loadWorkspace(nextId);
                  }}
                >
                  {institutions.map((org) => (
                    <option key={org.organization_id} value={org.organization_id}>
                      {org.name} ({tr.label(org.org_role)})
                    </option>
                  ))}
                </select>
              </label>
            )}

            {orgProfile && (
              <div className="consult-details-grid">
                <div className="consult-detail-box">
                  <h3>{tr("Public contact")}</h3>
                  <p>
                    {[
                      contactText(orgProfile.public_contact_info, "phone"),
                      contactText(orgProfile.public_contact_info, "email"),
                    ]
                      .filter(Boolean)
                      .join(" · ") || tr("Available through private support chat.")}
                  </p>
                  {contactText(orgProfile.public_contact_info, "hours") && (
                    <p className="field-hint">
                      {contactText(orgProfile.public_contact_info, "hours")}
                    </p>
                  )}
                </div>
                <div className="consult-detail-box">
                  <h3>{tr("Services & accessibility")}</h3>
                  <div className="consult-lang-list">
                    {orgProfile.services_offered.map((svc) => (
                      <span key={svc} className="place-badge">
                        {tr.label(svc)}
                      </span>
                    ))}
                    {orgProfile.accessibility_tags.map((tag) => (
                      <span key={tag} className="place-badge">
                        {tr.label(tag)}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </Card>

          <div className="reading-grid">
            <Card>
              <strong className="metric">{openRequestsCount}</strong>
              <p>{tr("Open assistance requests")}</p>
            </Card>
            <Card>
              <strong className="metric">{orgConversations.length}</strong>
              <p>{tr("Support conversations")}</p>
            </Card>
            <Card>
              <strong className="metric">{professionals.length}</strong>
              <p>{tr("Registered professionals")}</p>
            </Card>
            <Card>
              <strong className="metric">{avgQuality} / 5</strong>
              <p>
                {tr("Average service quality")} ({reviews.length} {tr("reviews")})
              </p>
            </Card>
          </div>

          <nav className="feature-tabs" aria-label={tr("Institutional sections")}>
            {(
              [
                ["requests", `${tr("Assistance requests")} (${requests.length})`],
                ["chats", `${tr("Support chats")} (${orgConversations.length})`],
                ["professionals", `${tr("Professionals")} (${professionals.length})`],
                ["reviews", `${tr("Private feedback")} (${reviews.length})`],
                ["guides", tr("Guides & listings")],
                ["profile", tr("Organization profile")],
              ] as const
            ).map(([tabKey, label]) => (
              <button
                key={tabKey}
                type="button"
                className={`inst-tab-btn${activeTab === tabKey ? " active" : ""}`}
                aria-pressed={activeTab === tabKey}
                onClick={() => setActiveTab(tabKey)}
              >
                {label}
              </button>
            ))}
          </nav>

          {activeTab === "requests" && (
            <Card>
              <div className="section-row">
                <h2>{tr("Incoming assistance requests")}</h2>
                <div className="reading-topic-chips" role="group" aria-label={tr("Filter requests")}>
                  {(["all", "submitted", "acknowledged", "in_progress", "closed"] as const).map(
                    (statusKey) => {
                      const count =
                        statusKey === "all"
                          ? requests.length
                          : requests.filter((r) => r.status === statusKey).length;
                      return (
                        <button
                          key={statusKey}
                          type="button"
                          aria-pressed={requestFilter === statusKey}
                          onClick={() => setRequestFilter(statusKey)}
                        >
                          {tr.label(statusKey)} ({count})
                        </button>
                      );
                    },
                  )}
                </div>
              </div>
              {!filteredRequests.length ? (
                <Empty>{tr("No assistance requests match this filter.")}</Empty>
              ) : (
                filteredRequests.map((r) => {
                  const matchedListing = r.service_listing_id
                    ? listingById.get(r.service_listing_id)
                    : undefined;
                  return (
                    <div key={r.id} className="reply-item">
                      <div className="section-row">
                        <p>
                          <strong>{tr.label(r.requester_type)}</strong> ·{" "}
                          <span className="status-pill">{tr.label(r.status)}</span>
                        </p>
                        <span className="field-hint">
                          {new Date(r.created_at).toLocaleString(tr.locale)}
                        </span>
                      </div>
                      {matchedListing && (
                        <p className="field-hint">
                          {tr("Requested listing")}: {matchedListing.name.text}
                        </p>
                      )}
                      {r.contact_info && (
                        <p className="field-hint">
                          {tr("Contact")}: {r.contact_info}
                        </p>
                      )}
                      {r.note && <p>{r.note}</p>}
                      <div className="action-row">
                        {r.status !== "acknowledged" && r.status !== "closed" && (
                          <Button
                            variant="primary"
                            disabled={busy}
                            onClick={() => void changeStatus(r.id, "acknowledged")}
                          >
                            {tr("Acknowledge request")}
                          </Button>
                        )}
                        {r.status !== "in_progress" && r.status !== "closed" && (
                          <Button
                            variant="secondary"
                            disabled={busy}
                            onClick={() => void changeStatus(r.id, "in_progress")}
                          >
                            {tr("Mark in progress")}
                          </Button>
                        )}
                        {r.status !== "closed" ? (
                          <Button
                            variant="quiet"
                            disabled={busy}
                            onClick={() => void changeStatus(r.id, "closed")}
                          >
                            {tr("Close request")}
                          </Button>
                        ) : (
                          <Button
                            variant="secondary"
                            disabled={busy}
                            onClick={() => void changeStatus(r.id, "in_progress")}
                          >
                            {tr("Reopen request")}
                          </Button>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </Card>
          )}

          {activeTab === "chats" && (
            <Card>
              <div className="section-row">
                <div>
                  <h2>{tr("Organization support conversations")}</h2>
                  <p className="field-hint">
                    {tr(
                      "Encrypted 1-to-1 chats started with your organization. Open a thread to reply privately.",
                    )}
                  </p>
                </div>
                <Button
                  variant="secondary"
                  disabled={busy}
                  onClick={() => void loadWorkspace(selectedOrgId)}
                >
                  {tr("Refresh chats")}
                </Button>
              </div>
              {!orgConversations.length ? (
                <Empty>{tr("No support conversations directed to this organization yet.")}</Empty>
              ) : (
                orgConversations.map((conv) => (
                  <div key={conv.id} className="reply-item">
                    <div className="section-row">
                      <div>
                        <span className="eyebrow">
                          {tr.label(conv.conversation_type)} · {tr.label(conv.status)}
                        </span>
                        <h3>
                          {conv.peer.display_name || `@${conv.peer.pseudonym_handle}`}
                        </h3>
                        <p className="field-hint">
                          {tr("Last updated")}: {new Date(conv.updated_at).toLocaleString(tr.locale)}
                        </p>
                      </div>
                      <Go page="conversation" id={conv.id} variant="primary">
                        {tr("Open & reply")}
                      </Go>
                    </div>
                  </div>
                ))
              )}
            </Card>
          )}

          {activeTab === "professionals" && (
            <>
              <Card>
                <h2>{tr("Professionals registered under your institution")}</h2>
                <p className="field-hint">
                  {tr(
                    "Professionals registered here sign in on the Sign in page using the email or phone number and password you assign.",
                  )}
                </p>
                {!professionals.length ? (
                  <Empty>{tr("No professionals registered under this institution yet.")}</Empty>
                ) : (
                  professionals.map((pro) => (
                    <div key={pro.id} className="reply-item">
                      <div className="section-row">
                        <div>
                          <span className="eyebrow">
                            {tr.label(pro.specialty)} · {tr.label(pro.verification_status)}
                          </span>
                          <h3>
                            {pro.display_name} (@{pro.pseudonym_handle})
                          </h3>
                          <p className="field-hint">
                            {[pro.email, pro.phone].filter(Boolean).join(" · ")}
                            {pro.license_number_ref ? ` · ${pro.license_number_ref}` : ""}
                          </p>
                          {pro.location_text && (
                            <p className="field-hint">{pro.location_text}</p>
                          )}
                        </div>
                        <Go page="consultation" id={pro.id} variant="secondary">
                          {tr("View public profile")}
                        </Go>
                      </div>
                    </div>
                  ))
                )}
              </Card>

              {isOrgAdmin ? (
                <Card>
                  <h2>{tr("Register a professional")}</h2>
                  <p className="field-hint">
                    {tr(
                      "Create a verified specialist account tied to your institution. Share their login email or phone and password securely so they can sign in and complete their profile.",
                    )}
                  </p>
                  <form
                    className="feature-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void registerProfessional(e.currentTarget);
                    }}
                  >
                    <fieldset disabled={busy}>
                      <div className="method-picker">
                        {(["email", "phone"] as const).map((m) => (
                          <label key={m}>
                            <input
                              type="radio"
                              name="proContactMethod"
                              value={m}
                              checked={proContactMethod === m}
                              onChange={() => setProContactMethod(m)}
                            />
                            <span>
                              {m === "email" ? tr("Email address") : tr("Phone number")}
                            </span>
                          </label>
                        ))}
                      </div>
                      <div className="buddy-time-grid">
                        {proContactMethod === "email" ? (
                          <Field
                            name="email"
                            label={tr("Professional email")}
                            type="email"
                            required
                            maxLength={254}
                          />
                        ) : (
                          <Field
                            name="phone"
                            label={tr("Professional phone (+251...)")}
                            type="tel"
                            required
                            maxLength={32}
                          />
                        )}
                        <Field
                          name="password"
                          label={tr("Initial password (min 8 chars)")}
                          type="password"
                          required
                          maxLength={128}
                        />
                      </div>
                      <div className="buddy-time-grid">
                        <Field
                          name="displayName"
                          label={tr("Full name / public display name")}
                          required
                          maxLength={120}
                        />
                        <label className="field">
                          {tr("Specialty")}
                          <select className="input" name="specialty" defaultValue="legal">
                            {PRO_SPECIALTIES.map((sp) => (
                              <option key={sp} value={sp}>
                                {tr.label(sp)}
                              </option>
                            ))}
                          </select>
                        </label>
                      </div>
                      <div className="buddy-time-grid">
                        <Field
                          name="pseudonymHandle"
                          label={tr("Public @handle (optional)")}
                          maxLength={32}
                        />
                        <Field
                          name="licenseNumberRef"
                          label={tr("License / registration ref (optional)")}
                          maxLength={128}
                        />
                      </div>
                      <div className="buddy-time-grid">
                        <Field
                          name="publicContact"
                          label={tr("Public clinic contact (optional)")}
                          maxLength={200}
                        />
                        <Field
                          name="locationText"
                          label={tr("Clinic or desk location (optional)")}
                          maxLength={255}
                        />
                      </div>
                      <Field
                        name="languages"
                        label={tr("Languages spoken (comma-separated, optional)")}
                        maxLength={200}
                      />
                      <Field
                        name="bioPublic"
                        label={tr("Public bio (optional)")}
                        type="textarea"
                        maxLength={1000}
                      />
                      <Button type="submit" loading={busy}>
                        {tr("Register professional")}
                      </Button>
                    </fieldset>
                  </form>
                </Card>
              ) : (
                <Card>
                  <p className="field-hint">
                    {tr("Only organization admins can register new professionals.")}
                  </p>
                </Card>
              )}
            </>
          )}

          {activeTab === "reviews" && (
            <Card>
              <div className="section-row">
                <div>
                  <h2>{tr("Private service feedback")}</h2>
                  <p className="field-hint">
                    {tr("Average quality")}: {avgQuality}/5 · {tr("Average accessibility")}:{" "}
                    {avgAccess}/5
                  </p>
                </div>
              </div>
              {!reviews.length ? (
                <Empty>{tr("No private service feedback received yet.")}</Empty>
              ) : (
                reviews.map((rev) => {
                  const isEditing = !rev.institution_response || editingReviewId === rev.id;
                  return (
                    <div key={rev.id} className="reply-item">
                      <div className="section-row">
                        <p>
                          <strong>
                            {tr("Quality")}: {rev.service_quality_score}/5 ·{" "}
                            {tr("Accessibility")}: {rev.accessibility_score}/5
                          </strong>
                          {rev.escalated_to_admin ? ` · ${tr("Escalated")}` : ""}
                        </p>
                        <span className="field-hint">
                          {new Date(rev.created_at).toLocaleDateString(tr.locale)}
                        </span>
                      </div>
                      {(rev.missing_services.length > 0 || rev.accessibility_issues.length > 0) && (
                        <div className="consult-lang-list">
                          {rev.missing_services.map((tag) => (
                            <span key={`m-${tag}`} className="place-badge">
                              {tr("Missing")}: {tr.label(tag)}
                            </span>
                          ))}
                          {rev.accessibility_issues.map((tag) => (
                            <span key={`a-${tag}`} className="place-badge">
                              {tr("Barrier")}: {tr.label(tag)}
                            </span>
                          ))}
                        </div>
                      )}
                      {rev.comment_sanitized && <p>{rev.comment_sanitized}</p>}
                      {rev.institution_response && editingReviewId !== rev.id && (
                        <div className="section-row">
                          <p className="field-hint">
                            {tr("Response")}: {rev.institution_response}
                            {rev.responded_at
                              ? ` (${new Date(rev.responded_at).toLocaleDateString(tr.locale)})`
                              : ""}
                          </p>
                          <Button
                            variant="quiet"
                            disabled={busy}
                            onClick={() => {
                              setEditingReviewId(rev.id);
                              setReplies((prev) => ({
                                ...prev,
                                [rev.id]: rev.institution_response ?? "",
                              }));
                            }}
                          >
                            {tr("Edit response")}
                          </Button>
                        </div>
                      )}
                      {isEditing && (
                        <div className="action-row">
                          <input
                            className="input"
                            aria-label={tr("Institutional response")}
                            placeholder={tr("Write a respectful response")}
                            value={replies[rev.id] ?? ""}
                            onChange={(e) =>
                              setReplies((prev) => ({ ...prev, [rev.id]: e.target.value }))
                            }
                          />
                          <Button
                            variant="secondary"
                            disabled={busy}
                            onClick={() => void sendReviewReply(rev.id)}
                          >
                            {rev.institution_response ? tr("Update response") : tr("Reply")}
                          </Button>
                          {rev.institution_response && (
                            <Button
                              variant="quiet"
                              disabled={busy}
                              onClick={() => setEditingReviewId(null)}
                            >
                              {tr("Cancel")}
                            </Button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </Card>
          )}

          {activeTab === "guides" && (
            <>
              <Card>
                <h2>{tr("Publish a guide or resource")}</h2>
                <p className="field-hint">
                  {tr(
                    "Submitted guides enter the human verification queue before appearing in Guidelines & help.",
                  )}
                </p>
                <form
                  className="feature-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void submitNewResource(e.currentTarget);
                  }}
                >
                  <fieldset disabled={busy}>
                    <div className="buddy-time-grid">
                      <label className="field">
                        {tr("Category")}
                        <select className="input" name="category" defaultValue="legal">
                          {RESOURCE_CATEGORIES.map((cat) => (
                            <option key={cat} value={cat}>
                              {tr.label(cat)}
                            </option>
                          ))}
                        </select>
                      </label>
                      <Field name="title" label={tr("Title")} required maxLength={200} />
                    </div>
                    <Field name="summary" label={tr("Short summary")} required maxLength={500} />
                    <Field
                      name="body"
                      label={tr("Full guidance")}
                      type="textarea"
                      required
                      maxLength={10000}
                    />
                    <div className="buddy-time-grid">
                      <Field name="contactLabel" label={tr("Contact label (optional)")} maxLength={64} />
                      <Field name="contactNumber" label={tr("Helpline number (optional)")} maxLength={32} />
                    </div>
                    <div className="buddy-time-grid">
                      <Field name="externalUrl" label={tr("Reference URL (optional)")} type="url" maxLength={500} />
                      <Field name="tags" label={tr("Tags (comma-separated, optional)")} maxLength={200} />
                    </div>
                    <Field
                      name="sourceProvenance"
                      label={tr("Source provenance")}
                      value={`${selectedOrg?.name ?? "Partner"} official guidance`}
                      required
                      maxLength={255}
                    />
                    <Button type="submit" loading={busy}>
                      {tr("Publish guide for review")}
                    </Button>
                  </fieldset>
                </form>
              </Card>

              {myResources.length > 0 && (
                <Card>
                  <h2>{tr("Your submitted guides")}</h2>
                  {myResources.map((resItem) => (
                    <div key={resItem.id} className="reply-item">
                      <span className="eyebrow">
                        {tr.label(resItem.category)} · {tr.label(resItem.status)}
                      </span>
                      <h3>{resItem.title.text}</h3>
                      <p className="field-hint">{resItem.summary.text}</p>
                    </div>
                  ))}
                </Card>
              )}

              <Card>
                <div className="section-row">
                  <div>
                    <h2>{tr("Your service listings")}</h2>
                    <p className="field-hint">
                      {isOrgAdmin
                        ? tr(
                            "Organization admins can update operating hours and referral acceptance directly on approved listings.",
                          )
                        : tr(
                            "Only organization admins can edit listing hours or referral availability.",
                          )}
                    </p>
                  </div>
                  <Button
                    variant="secondary"
                    onClick={() => setShowNewListingForm((v) => !v)}
                  >
                    {showNewListingForm ? tr("Hide new listing form") : tr("Submit new listing")}
                  </Button>
                </div>

                {!listings.length ? (
                  <Empty>{tr("No service listings linked to this organization yet.")}</Empty>
                ) : (
                  listings.map((item) => (
                    <div key={item.id} className="reply-item">
                      <div className="section-row">
                        <div>
                          <span className="eyebrow">
                            {tr.label(item.category)} · {tr.label(item.verification_status)}
                            {item.availability_verified ? ` · ${tr("Availability verified")}` : ""}
                          </span>
                          <h3>{item.name.text}</h3>
                          <p className="field-hint">
                            {[item.address_text, item.woreda, item.zone, item.region]
                              .filter(Boolean)
                              .join(" · ")}
                          </p>
                        </div>
                        {item.last_checked_at && (
                          <span className="field-hint">
                            {tr("Last checked")}:{" "}
                            {new Date(item.last_checked_at).toLocaleDateString(tr.locale)}
                          </span>
                        )}
                      </div>
                      {isOrgAdmin && item.verification_status === "approved" ? (
                        <form
                          className="feature-form"
                          onSubmit={(e) => {
                            e.preventDefault();
                            void saveListingUpdate(item.id);
                          }}
                        >
                          <div className="buddy-time-grid">
                            <label className="field">
                              {tr("Operating hours")}
                              <input
                                className="input"
                                maxLength={200}
                                value={listingHours[item.id] ?? item.operating_hours ?? ""}
                                onChange={(e) =>
                                  setListingHours((prev) => ({
                                    ...prev,
                                    [item.id]: e.target.value,
                                  }))
                                }
                              />
                            </label>
                            <label className="check-label">
                              <input
                                type="checkbox"
                                checked={listingReferrals[item.id] ?? item.accepts_referrals}
                                onChange={(e) =>
                                  setListingReferrals((prev) => ({
                                    ...prev,
                                    [item.id]: e.target.checked,
                                  }))
                                }
                              />
                              {tr("Currently accepting referrals")}
                            </label>
                          </div>
                          <Button type="submit" variant="secondary" loading={busy}>
                            {tr("Save listing updates")}
                          </Button>
                        </form>
                      ) : (
                        <p className="field-hint">
                          {tr("Hours")}: {item.operating_hours || tr("Not specified")} ·{" "}
                          {item.accepts_referrals
                            ? tr("Accepting referrals")
                            : tr("Referrals paused")}
                        </p>
                      )}
                    </div>
                  ))
                )}
              </Card>

              {showNewListingForm && (
                <Card>
                  <h2>{tr("Submit a new service listing")}</h2>
                  <p className="field-hint">
                    {tr(
                      "New listings enter a human verification queue before appearing in the public directory.",
                    )}
                  </p>
                  <form
                    className="feature-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void submitNewListing(e.currentTarget);
                    }}
                  >
                    <fieldset disabled={busy}>
                      <Field name="listingName" label={tr("Service or facility name")} required maxLength={200} />
                      <div className="buddy-time-grid">
                        <label className="field">
                          {tr("Category")}
                          <select className="input" name="category" defaultValue="one_stop_centre">
                            {LISTING_CATEGORIES.map((cat) => (
                              <option key={cat} value={cat}>
                                {tr.label(cat)}
                              </option>
                            ))}
                          </select>
                        </label>
                        <Field
                          name="region"
                          label={tr("Region")}
                          value={selectedOrg?.region ?? ""}
                          required
                          maxLength={100}
                        />
                      </div>
                      <div className="buddy-time-grid">
                        <Field name="zone" label={tr("Zone / subcity (optional)")} maxLength={100} />
                        <Field name="woreda" label={tr("Woreda (optional)")} maxLength={100} />
                      </div>
                      <Field name="addressText" label={tr("Address or intake location (optional)")} maxLength={300} />
                      <div className="buddy-time-grid">
                        <Field name="phoneLabel" label={tr("Phone label (optional)")} maxLength={64} />
                        <Field name="phoneNumber" label={tr("Phone number (optional)")} maxLength={32} />
                      </div>
                      <Field name="operatingHours" label={tr("Operating hours (optional)")} maxLength={200} />
                      <div className="field">
                        <span>{tr("Accessibility features (optional)")}</span>
                        <div className="review-chip-grid">
                          {ACCESSIBILITY_OPTIONS.map((tag) => (
                            <label key={tag} className="review-chip">
                              <input
                                type="checkbox"
                                checked={newListingTags.includes(tag)}
                                onChange={() =>
                                  setNewListingTags((prev) =>
                                    prev.includes(tag)
                                      ? prev.filter((item) => item !== tag)
                                      : [...prev, tag],
                                  )
                                }
                              />
                              <span>{tr.label(tag)}</span>
                            </label>
                          ))}
                        </div>
                      </div>
                      <Field
                        name="sourceProvenance"
                        label={tr("Source provenance")}
                        value={`${selectedOrg?.name ?? "Organization"} intake`}
                        required
                        maxLength={255}
                      />
                      <Button type="submit" loading={busy}>
                        {tr("Submit listing for verification")}
                      </Button>
                    </fieldset>
                  </form>
                </Card>
              )}
            </>
          )}

          {activeTab === "profile" && orgProfile && (
            <Card>
              <h2>{tr("Update organization profile")}</h2>
              <p className="field-hint">
                {isOrgAdmin
                  ? tr("Keep your public directory profile, intake hours, and contact information accurate.")
                  : tr("Only organization admins can edit organization profile details.")}
              </p>
              <form
                key={orgProfile.id + (orgProfile.verified_at ?? "")}
                className="feature-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  void saveOrgProfile(e.currentTarget);
                }}
              >
                <fieldset disabled={busy || !isOrgAdmin}>
                  <Field
                    name="name"
                    label={tr("Organization name")}
                    value={orgProfile.name}
                    required
                    maxLength={200}
                  />
                  <div className="buddy-time-grid">
                    <label className="field">
                      {tr("Organization type")}
                      <select
                        className="input"
                        name="orgType"
                        defaultValue={orgProfile.org_type}
                      >
                        {ORG_TYPES.map((opt) => (
                          <option key={opt} value={opt}>
                            {tr.label(opt)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <Field
                      name="region"
                      label={tr("Region")}
                      value={orgProfile.region ?? ""}
                      required
                      maxLength={100}
                    />
                  </div>
                  <div className="buddy-time-grid">
                    <Field
                      name="zone"
                      label={tr("Zone / subcity (optional)")}
                      value={orgProfile.zone ?? ""}
                      maxLength={100}
                    />
                    <Field
                      name="woreda"
                      label={tr("Woreda (optional)")}
                      value={orgProfile.woreda ?? ""}
                      maxLength={100}
                    />
                  </div>
                  <Field
                    name="descriptionEn"
                    label={tr("About & services description")}
                    type="textarea"
                    value={orgProfile.description.text}
                    maxLength={2000}
                  />
                  <div className="buddy-time-grid">
                    <Field
                      name="publicPhone"
                      label={tr("Public phone (optional)")}
                      value={contactText(orgProfile.public_contact_info, "phone") ?? ""}
                      maxLength={64}
                    />
                    <Field
                      name="publicEmail"
                      label={tr("Public intake email (optional)")}
                      type="email"
                      value={contactText(orgProfile.public_contact_info, "email") ?? ""}
                      maxLength={120}
                    />
                  </div>
                  <div className="buddy-time-grid">
                    <Field
                      name="publicHours"
                      label={tr("Operating hours (optional)")}
                      value={contactText(orgProfile.public_contact_info, "hours") ?? ""}
                      maxLength={200}
                    />
                    <Field
                      name="publicAddress"
                      label={tr("Public address (optional)")}
                      value={contactText(orgProfile.public_contact_info, "address") ?? ""}
                      maxLength={250}
                    />
                  </div>
                  <Field
                    name="servicesOffered"
                    label={tr("Services offered (comma-separated)")}
                    value={orgProfile.services_offered.join(", ")}
                    maxLength={500}
                  />
                  <Field
                    name="accessibilityTags"
                    label={tr("Accessibility tags (comma-separated)")}
                    value={orgProfile.accessibility_tags.join(", ")}
                    maxLength={500}
                  />
                  <label className="check-label">
                    <input
                      type="checkbox"
                      checked={profileAllowsRequests}
                      onChange={(e) => setProfileAllowsRequests(e.target.checked)}
                    />
                    {tr("Allow online assistance requests & support chat")}
                  </label>
                  {isOrgAdmin && (
                    <Button type="submit" loading={busy}>
                      {tr("Save organization profile")}
                    </Button>
                  )}
                </fieldset>
              </form>
            </Card>
          )}
        </>
      )}
    </>
  );
}
