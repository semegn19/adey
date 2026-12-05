"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { useUiTranslation } from "@/context/LocaleContext";
import { ApiError, apiClient } from "@/lib/api-client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { ConversationItem } from "@/types/phase3";
import type {
  InstitutionProfessionalItem,
  ProSpecialtyOption,
  StudioEducationalItem,
} from "@/types/phase5";
import { Empty, Go, Notice, Title } from "./shared";

type ProfessionalTab = "chats" | "profile" | "guides";
type MediaTypeOption = "article" | "blog" | "video_link" | "guide";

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

const MEDIA_TYPES: readonly MediaTypeOption[] = ["guide", "article", "blog", "video_link"];

export function ProfessionalWorkspace() {
  const { user, status: authStatus } = useAuth();
  const tr = useUiTranslation();
  const ready = authStatus !== "loading";

  const [activeTab, setActiveTab] = useState<ProfessionalTab>("chats");
  const [professional, setProfessional] = useState<InstitutionProfessionalItem | null>(null);
  const [myEducational, setMyEducational] = useState<StudioEducationalItem[]>([]);
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  // Editable profile fields
  const [displayName, setDisplayName] = useState("");
  const [pseudonymHandle, setPseudonymHandle] = useState("");
  const [specialty, setSpecialty] = useState<ProSpecialtyOption>("therapist");
  const [licenseNumberRef, setLicenseNumberRef] = useState("");
  const [publicContact, setPublicContact] = useState("");
  const [locationText, setLocationText] = useState("");
  const [languagesText, setLanguagesText] = useState("");
  const [bioPublic, setBioPublic] = useState("");

  // Inline educational edit state
  const [editingGuideId, setEditingGuideId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editSummary, setEditSummary] = useState("");
  const [editBody, setEditBody] = useState("");
  const [editMediaUrl, setEditMediaUrl] = useState("");
  const [editTagsText, setEditTagsText] = useState("");

  const syncProfileForm = useCallback((pro: InstitutionProfessionalItem) => {
    setDisplayName(pro.display_name || "");
    setPseudonymHandle(pro.pseudonym_handle || "");
    const nextSpec = PRO_SPECIALTIES.includes(pro.specialty as ProSpecialtyOption)
      ? (pro.specialty as ProSpecialtyOption)
      : "other";
    setSpecialty(nextSpec);
    setLicenseNumberRef(pro.license_number_ref || "");
    setPublicContact(pro.public_contact || "");
    setLocationText(pro.location_text || "");
    setLanguagesText((pro.languages ?? []).join(", "));
    setBioPublic(pro.bio_public || "");
  }, []);

  const loadWorkspace = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [ws, msgRes] = await Promise.all([
        apiClient.institutions.professionalWorkspace(),
        apiClient.messages.list().catch(() => ({ conversations: [], messages: [] })),
      ]);
      setProfessional(ws.professional);
      setMyEducational(ws.myEducational ?? []);
      setConversations(
        (msgRes.conversations ?? []).filter(
          (c) => c.conversation_type === "user_to_professional" && !c.is_initiator,
        ),
      );
      syncProfileForm(ws.professional);
    } catch (e) {
      if (e instanceof ApiError && (e.status === 403 || e.status === 404)) {
        setProfessional(null);
      } else {
        setError(
          e instanceof ApiError
            ? tr.apiError(e, e.code)
            : tr("Please try again."),
        );
      }
    } finally {
      setLoading(false);
    }
  }, [syncProfileForm, tr]);

  useEffect(() => {
    if (!ready) return;
    if (!user || user.isGuest) {
      const timer = window.setTimeout(() => setLoading(false), 0);
      return () => window.clearTimeout(timer);
    }
    const timer = window.setTimeout(() => {
      void loadWorkspace();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadWorkspace, ready, user]);

  async function saveProfile() {
    setError(null);
    setMessage(null);
    const trimmedName = displayName.trim();
    if (trimmedName.length < 2) {
      setError(tr("Display name must be at least 2 characters."));
      return;
    }
    const languages = languagesText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    setBusy(true);
    try {
      const res = await apiClient.institutions.updateProfessionalProfile({
        displayName: trimmedName,
        ...(pseudonymHandle.trim() ? { pseudonymHandle: pseudonymHandle.trim() } : {}),
        specialty,
        licenseNumberRef: licenseNumberRef.trim() || null,
        publicContact: publicContact.trim() || null,
        locationText: locationText.trim() || null,
        languages,
        bioPublic: bioPublic.trim() || null,
      });
      setProfessional(res.professional);
      syncProfileForm(res.professional);
      setMessage(tr("Your professional profile has been updated."));
    } catch (e) {
      setError(
        e instanceof ApiError
          ? tr.apiError(e, e.code)
          : tr("Please try again."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function publishGuide(form: HTMLFormElement) {
    setError(null);
    setMessage(null);
    const fd = new FormData(form);
    const mediaType = String(fd.get("mediaType") || "guide") as MediaTypeOption;
    const title = String(fd.get("title") || "").trim();
    const summary = String(fd.get("summary") || "").trim();
    const body = String(fd.get("body") || "").trim();
    const mediaUrl = String(fd.get("mediaUrl") || "").trim();
    const tags = String(fd.get("tags") || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    if (title.length < 3 || summary.length < 10 || body.length < 10) {
      setError(tr("Please enter a title, summary, and full guide body."));
      return;
    }

    setBusy(true);
    try {
      const res = await apiClient.institutions.createEducational({
        mediaType,
        title,
        summary,
        body,
        ...(mediaUrl ? { mediaUrl } : {}),
        ...(tags.length ? { tags } : {}),
      });
      setMyEducational((prev) => [res.item, ...prev]);
      form.reset();
      setMessage(
        res.item.status === "published"
          ? tr("Guide published to Guidelines & help.")
          : tr("Guide submitted for verification."),
      );
    } catch (e) {
      setError(
        e instanceof ApiError
          ? tr.apiError(e, e.code)
          : tr("Please try again."),
      );
    } finally {
      setBusy(false);
    }
  }

  function startEditGuide(item: StudioEducationalItem) {
    setEditingGuideId(item.id);
    setEditTitle(item.title.text);
    setEditSummary(item.summary.text);
    setEditBody(item.body.text);
    setEditMediaUrl(item.media_url ?? "");
    setEditTagsText((item.tags ?? []).join(", "));
  }

  async function saveGuideEdit(contentId: string) {
    setError(null);
    setMessage(null);
    const tags = editTagsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    setBusy(true);
    try {
      const res = await apiClient.institutions.updateEducational({
        contentId,
        title: editTitle.trim(),
        summary: editSummary.trim(),
        body: editBody.trim(),
        mediaUrl: editMediaUrl.trim() || null,
        tags,
      });
      setMyEducational((prev) => prev.map((it) => (it.id === contentId ? res.item : it)));
      setEditingGuideId(null);
      setMessage(tr("Guide updated."));
    } catch (e) {
      setError(
        e instanceof ApiError
          ? tr.apiError(e, e.code)
          : tr("Please try again."),
      );
    } finally {
      setBusy(false);
    }
  }

  async function unpublishGuide(contentId: string) {
    setError(null);
    setMessage(null);
    setBusy(true);
    try {
      const res = await apiClient.institutions.updateEducational({
        contentId,
        unpublish: true,
      });
      setMyEducational((prev) => prev.map((it) => (it.id === contentId ? res.item : it)));
      if (editingGuideId === contentId) setEditingGuideId(null);
      setMessage(tr("Guide unpublished."));
    } catch (e) {
      setError(
        e instanceof ApiError
          ? tr.apiError(e, e.code)
          : tr("Please try again."),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Title
        title={tr("Professional portal")}
        description={tr(
          "Manage your public consultation profile, reply to incoming user chats, and publish guides under your affiliated institution.",
        )}
      />

      {error && <Alert>{error}</Alert>}
      {message && (
        <p className="status-pill" role="status">
          {message}
        </p>
      )}

      {!ready || loading ? (
        <Skeleton />
      ) : !user || user.isGuest ? (
        <Card>
          <Empty>
            {tr("Please sign in with the professional credentials issued by your institution.")}
          </Empty>
        </Card>
      ) : !professional ? (
        <Card>
          <h2>{tr("No professional profile linked to this account")}</h2>
          <Notice>
            {tr(
              "Professional accounts are registered directly by a verified partner institution. Ask your organization administrator to register your professional account from the Institutional portal, then sign in with the email or phone number and password they set.",
            )}
          </Notice>
          <div className="action-row">
            <Go page="partner" variant="secondary">
              {tr("Partner portal")}
            </Go>
            <Go page="consultation" variant="quiet">
              {tr("Public professionals directory")}
            </Go>
          </div>
        </Card>
      ) : (
        <>
          <Card>
            <div className="section-row">
              <div>
                <span className="eyebrow">
                  {tr.label(professional.specialty)} · {tr.label(professional.verification_status)}
                  {professional.organization_name ? ` · ${professional.organization_name}` : ""}
                </span>
                <h2>
                  {professional.display_name} (@{professional.pseudonym_handle})
                </h2>
                <p className="field-hint">
                  {[professional.email, professional.phone, professional.location_text]
                    .filter(Boolean)
                    .join(" · ") || tr("Complete your profile details so users know how to reach you.")}
                </p>
              </div>
              <div className="action-row">
                <Go page="consultation" id={professional.id} variant="secondary">
                  {tr("View public profile")}
                </Go>
                <Go page="gatherings" variant="quiet">
                  {tr("Group sessions")}
                </Go>
              </div>
            </div>
          </Card>

          <nav className="feature-tabs" aria-label={tr("Professional workspace sections")}>
            <button
              type="button"
              className={`inst-tab-btn${activeTab === "chats" ? " active" : ""}`}
              onClick={() => setActiveTab("chats")}
            >
              {tr("User chats")} ({conversations.length})
            </button>
            <button
              type="button"
              className={`inst-tab-btn${activeTab === "profile" ? " active" : ""}`}
              onClick={() => setActiveTab("profile")}
            >
              {tr("My profile")}
            </button>
            <button
              type="button"
              className={`inst-tab-btn${activeTab === "guides" ? " active" : ""}`}
              onClick={() => setActiveTab("guides")}
            >
              {tr("Publish guides")} ({myEducational.length})
            </button>
          </nav>

          {activeTab === "chats" && (
            <Card>
              <div className="section-row">
                <div>
                  <h2>{tr("Incoming consultation chats")}</h2>
                  <p className="field-hint">
                    {tr(
                      "Encrypted 1-to-1 consultation threads initiated by users. Open a conversation to reply privately.",
                    )}
                  </p>
                </div>
                <Button
                  variant="secondary"
                  disabled={busy}
                  onClick={() => void loadWorkspace()}
                >
                  {tr("Refresh chats")}
                </Button>
              </div>
              {!conversations.length ? (
                <Empty>{tr("No consultation messages from users yet.")}</Empty>
              ) : (
                conversations.map((conv) => (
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

          {activeTab === "profile" && (
            <Card>
              <h2>{tr("Set up & update your consultation profile")}</h2>
              <Notice>
                {tr(
                  "Updates appear on your public consultation card for users seeking support.",
                )}
              </Notice>
              <form
                className="feature-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  void saveProfile();
                }}
              >
                <fieldset disabled={busy}>
                  <div className="buddy-time-grid">
                    <label className="field">
                      {tr("Display name")}
                      <input
                        className="input"
                        required
                        minLength={2}
                        maxLength={120}
                        value={displayName}
                        onChange={(e) => setDisplayName(e.target.value)}
                      />
                    </label>
                    <label className="field">
                      {tr("Public handle")}
                      <input
                        className="input"
                        minLength={3}
                        maxLength={32}
                        value={pseudonymHandle}
                        onChange={(e) => setPseudonymHandle(e.target.value)}
                      />
                    </label>
                  </div>
                  <div className="buddy-time-grid">
                    <label className="field">
                      {tr("Specialty")}
                      <select
                        className="input"
                        value={specialty}
                        onChange={(e) => setSpecialty(e.target.value as ProSpecialtyOption)}
                      >
                        {PRO_SPECIALTIES.map((spec) => (
                          <option key={spec} value={spec}>
                            {tr.label(spec)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="field">
                      {tr("License reference (optional)")}
                      <input
                        className="input"
                        maxLength={128}
                        value={licenseNumberRef}
                        onChange={(e) => setLicenseNumberRef(e.target.value)}
                      />
                    </label>
                  </div>
                  <div className="buddy-time-grid">
                    <label className="field">
                      {tr("Public contact (optional)")}
                      <input
                        className="input"
                        maxLength={200}
                        value={publicContact}
                        onChange={(e) => setPublicContact(e.target.value)}
                      />
                    </label>
                    <label className="field">
                      {tr("Location / clinic area (optional)")}
                      <input
                        className="input"
                        maxLength={255}
                        value={locationText}
                        onChange={(e) => setLocationText(e.target.value)}
                      />
                    </label>
                  </div>
                  <label className="field">
                    {tr("Languages spoken (comma-separated, e.g. en, am, om)")}
                    <input
                      className="input"
                      maxLength={120}
                      value={languagesText}
                      onChange={(e) => setLanguagesText(e.target.value)}
                    />
                  </label>
                  <label className="field">
                    {tr("Public biography")}
                    <textarea
                      className="input"
                      rows={4}
                      maxLength={1000}
                      value={bioPublic}
                      onChange={(e) => setBioPublic(e.target.value)}
                    />
                  </label>
                  <Button type="submit" loading={busy}>
                    {tr("Save professional profile")}
                  </Button>
                </fieldset>
              </form>
            </Card>
          )}

          {activeTab === "guides" && (
            <>
              <Card>
                <h2>{tr("Publish a guide")}</h2>
                <p className="field-hint">
                  {tr(
                    "Verified professionals can publish trauma-informed educational guides and resources.",
                  )}
                </p>
                <form
                  className="feature-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void publishGuide(e.currentTarget);
                  }}
                >
                  <fieldset disabled={busy}>
                    <div className="buddy-time-grid">
                      <label className="field">
                        {tr("Format")}
                        <select className="input" name="mediaType" defaultValue="guide">
                          {MEDIA_TYPES.map((mt) => (
                            <option key={mt} value={mt}>
                              {tr.label(mt)}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="field">
                        {tr("Title")}
                        <input
                          className="input"
                          name="title"
                          required
                          minLength={3}
                          maxLength={200}
                        />
                      </label>
                    </div>
                    <label className="field">
                      {tr("Short summary")}
                      <input
                        className="input"
                        name="summary"
                        required
                        minLength={10}
                        maxLength={500}
                      />
                    </label>
                    <label className="field">
                      {tr("Full guidance")}
                      <textarea
                        className="input"
                        name="body"
                        rows={5}
                        required
                        minLength={10}
                        maxLength={15000}
                      />
                    </label>
                    <div className="buddy-time-grid">
                      <label className="field">
                        {tr("Video or reference link (optional)")}
                        <input
                          className="input"
                          name="mediaUrl"
                          type="url"
                          maxLength={500}
                        />
                      </label>
                      <label className="field">
                        {tr("Tags (comma-separated, optional)")}
                        <input className="input" name="tags" maxLength={200} />
                      </label>
                    </div>
                    <Button type="submit" loading={busy}>
                      {tr("Publish guide")}
                    </Button>
                  </fieldset>
                </form>
              </Card>

              <Card>
                <h2>{tr("Your guides")}</h2>
                {!myEducational.length ? (
                  <Empty>{tr("You have not published any guides yet.")}</Empty>
                ) : (
                  myEducational.map((item) => {
                    const isEditing = editingGuideId === item.id;
                    return (
                      <div key={item.id} className="reply-item">
                        <div className="section-row">
                          <div>
                            <span className="eyebrow">
                              {tr.label(item.media_type)} · {tr.label(item.status)}
                            </span>
                            <h3>{item.title.text}</h3>
                            <p className="field-hint">{item.summary.text}</p>
                          </div>
                          <div className="action-row">
                            {item.status === "published" && (
                              <Go page="guide" id={item.id} variant="quiet">
                                {tr("View guide")}
                              </Go>
                            )}
                            {!isEditing && (
                              <Button
                                variant="secondary"
                                disabled={busy}
                                onClick={() => startEditGuide(item)}
                              >
                                {tr("Edit guide")}
                              </Button>
                            )}
                            {item.status !== "unpublished" && (
                              <Button
                                variant="quiet"
                                disabled={busy}
                                onClick={() => void unpublishGuide(item.id)}
                              >
                                {tr("Unpublish")}
                              </Button>
                            )}
                          </div>
                        </div>

                        {isEditing && (
                          <form
                            className="feature-form"
                            onSubmit={(e) => {
                              e.preventDefault();
                              void saveGuideEdit(item.id);
                            }}
                          >
                            <fieldset disabled={busy}>
                              <label className="field">
                                {tr("Title")}
                                <input
                                  className="input"
                                  required
                                  minLength={3}
                                  maxLength={200}
                                  value={editTitle}
                                  onChange={(e) => setEditTitle(e.target.value)}
                                />
                              </label>
                              <label className="field">
                                {tr("Short summary")}
                                <input
                                  className="input"
                                  required
                                  minLength={10}
                                  maxLength={500}
                                  value={editSummary}
                                  onChange={(e) => setEditSummary(e.target.value)}
                                />
                              </label>
                              <label className="field">
                                {tr("Full guidance")}
                                <textarea
                                  className="input"
                                  rows={5}
                                  required
                                  minLength={10}
                                  maxLength={15000}
                                  value={editBody}
                                  onChange={(e) => setEditBody(e.target.value)}
                                />
                              </label>
                              <div className="buddy-time-grid">
                                <label className="field">
                                  {tr("Video or reference link (optional)")}
                                  <input
                                    className="input"
                                    type="url"
                                    maxLength={500}
                                    value={editMediaUrl}
                                    onChange={(e) => setEditMediaUrl(e.target.value)}
                                  />
                                </label>
                                <label className="field">
                                  {tr("Tags (comma-separated, optional)")}
                                  <input
                                    className="input"
                                    maxLength={200}
                                    value={editTagsText}
                                    onChange={(e) => setEditTagsText(e.target.value)}
                                  />
                                </label>
                              </div>
                              <div className="action-row">
                                <Button type="submit" loading={busy}>
                                  {tr("Save changes")}
                                </Button>
                                <Button
                                  variant="quiet"
                                  disabled={busy}
                                  onClick={() => setEditingGuideId(null)}
                                >
                                  {tr("Cancel")}
                                </Button>
                              </div>
                            </fieldset>
                          </form>
                        )}
                      </div>
                    );
                  })
                )}
              </Card>
            </>
          )}
        </>
      )}
    </>
  );
}
