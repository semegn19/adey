"use client";
import { useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { useAuth } from "@/context/AuthContext";
import { apiClient, ApiError } from "@/lib/api-client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  HomeSlideArt,
  ReadingIllustration,
  readingArtKind,
  type HomeSlideArtKind,
} from "@/components/brand";
import { CIRCLE_TONES, CirclePostCard } from "@/components/connected/community";
import { Card } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { PageGuideButton } from "@/components/protected/page-guide";
import { resources as fallbackResources } from "@/lib/prototype-content";
import { useFeatures } from "./feature-provider";
import {
  Act,
  Empty,
  Go,
  ListenButton,
  Notice,
  Title,
  route,
} from "./shared";
import type {
  AssessmentAnswer,
  AssessmentBundleResponse,
  AssessmentContextRelation,
  AssessmentEvaluateResponse,
  AssessmentFrequency,
  EducationalItem,
  MoodCheckInItem,
  MoodValue,
  ResourceItem,
} from "@/types/phase2";
import type { CircleItem, ForumPostItem } from "@/types/phase3";

const slides: ReadonlyArray<{
  topic: string;
  title: string;
  body: string;
  page: string;
  label: string;
  art: HomeSlideArtKind;
  tone: "bloom" | "sage" | "lilac" | "rose" | "peach";
}> = [
  {
    topic: "Circles",
    title: "Life blooms better together.",
    body: "A little care. A little community. Room to be yourself.",
    page: "circles",
    label: "Find your circle",
    art: "flower",
    tone: "bloom",
  },
  {
    topic: "Emergency helplines",
    title: "Free & verified lines when you need help.",
    body: "Call 7711 (EWLA), 907 (ambulance), 991 (police), and audited support hotlines in one tap.",
    page: "helplines",
    label: "View helplines",
    art: "phone",
    tone: "rose",
  },
  {
    topic: "Guidelines & help",
    title: "Your questions deserve care.",
    body: "Explore health, relationships, and practical ways to look after yourself.",
    page: "guidelines",
    label: "Guidelines & help",
    art: "book",
    tone: "sage",
  },
  {
    topic: "Private conversations",
    title: "Connection, at your pace.",
    body: "Start a private conversation. You choose who you speak with.",
    page: "messages",
    label: "Private conversations",
    art: "chat",
    tone: "lilac",
  },
  {
    topic: "Health & reading",
    title: "Daily reading & gentle answers.",
    body: "Articles and reflections from verified professionals in our community.",
    page: "reading",
    label: "View all reading",
    art: "heart",
    tone: "rose",
  },
  {
    topic: "Walking buddy",
    title: "A little company on the way.",
    body: "Stay connected with someone you trust on the way.",
    page: "buddy",
    label: "Walking buddy",
    art: "walk",
    tone: "sage",
  },
  {
    topic: "Relationship check-in",
    title: "How does your relationship feel?",
    body: "Reflect on boundaries and the support you might want. You can skip any question.",
    page: "assessment",
    label: "Check in",
    art: "heart",
    tone: "peach",
  },
];

function normalizeCategory(category: string): string {
  if (category === "emergency_contact") return "emergency";
  return category;
}

const GUIDE_CATEGORIES = new Set([
  "emergency_contact",
  "legal",
  "health",
  "emotional",
  "social",
  "financial",
  "other",
]);

function categoryStyleKey(category: string): string {
  return GUIDE_CATEGORIES.has(category) ? category : "other";
}

function GuideCategoryIcon({
  category,
  size = 15,
}: {
  category: string;
  size?: number;
}) {
  const paths: Record<string, string> = {
    emergency_contact:
      "M12 21s-7-4.5-7-10V5.5L12 3l7 2.5V11c0 5.5-7 10-7 10Zm-2.5-9.5h5M12 9v5",
    legal:
      "M12 4v16M7 20h10M5 8h14M7 8l-2.5 5a2.5 2.5 0 0 0 5 0L7 8Zm10 0-2.5 5a2.5 2.5 0 0 0 5 0L17 8Z",
    health:
      "M19.5 7.2a4.5 4.5 0 0 0-6.4 0L12 8.3l-1.1-1.1a4.5 4.5 0 0 0-6.4 6.4L12 21l7.5-7.4a4.5 4.5 0 0 0 0-6.4Z",
    emotional:
      "M12 3c2 2.8 4 5 4 8a4 4 0 1 1-8 0c0-3 2-5.2 4-8Zm-6 9.5c1.5.5 3 2 3.5 4M18 12.5c-1.5.5-3 2-3.5 4",
    social:
      "M16 20v-1.5a3.5 3.5 0 0 0-3.5-3.5h-5A3.5 3.5 0 0 0 4 18.5V20M10 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm10 9v-1.5a3.5 3.5 0 0 0-2.5-3.3M15.5 4.3a3.5 3.5 0 0 1 0 6.4",
    financial:
      "M4 7.5A2.5 2.5 0 0 1 6.5 5h11A2.5 2.5 0 0 1 20 7.5v9A2.5 2.5 0 0 1 17.5 19h-11A2.5 2.5 0 0 1 4 16.5v-9Zm11 4.5h5M16.5 12h.01",
    other:
      "M12 6v14M4 4.5h5.5A2.5 2.5 0 0 1 12 7a2.5 2.5 0 0 1 2.5-2.5H20v14.5h-5.5A2.5 2.5 0 0 0 12 21a2.5 2.5 0 0 0-2.5-2H4V4.5Z",
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[categoryStyleKey(category)]} />
    </svg>
  );
}

export function HomeFeature() {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { data, t } = useFeatures(),
    { user } = useAuth();
  const [slide, setSlide] = useState(0),
    [paused, setPaused] = useState(false);
  const swipeStart = useRef<{ id: number; x: number; y: number } | null>(null);
  const [communityPosts, setCommunityPosts] = useState<ForumPostItem[]>([]);
  const [communityCircles, setCommunityCircles] = useState<CircleItem[]>([]);
  const [openHomeReplies, setOpenHomeReplies] = useState<Record<string, boolean>>({});
  const [latestMood, setLatestMood] = useState<MoodCheckInItem | null>(null);
  const [moodBusy, setMoodBusy] = useState(false);
  const [moodError, setMoodError] = useState<string | null>(null);
  const [moodJustSaved, setMoodJustSaved] = useState(false);
  const [eduItems, setEduItems] = useState<EducationalItem[]>([]);

  useEffect(() => {
    if (paused || matchMedia("(prefers-reduced-motion: reduce)").matches)
      return;
    const timer = setInterval(() => {
      if (!document.hidden) setSlide((n) => (n + 1) % slides.length);
    }, 2600);
    return () => clearInterval(timer);
  }, [paused]);

  useEffect(() => {
    if (!user?.id) return;
    const controller = new AbortController();
    Promise.all([
      apiClient.selfCare.get(language, { signal: controller.signal }),
      apiClient.resources.list({ lang: language }, { signal: controller.signal }),
      apiClient.posts.list({ limit: 4 }, { signal: controller.signal }),
    ])
      .then(([care, res, community]) => {
        if (controller.signal.aborted) return;
        setLatestMood(care.latestMood);
        setEduItems(res.educational);
        setCommunityPosts(community.posts);
        setCommunityCircles(community.circles);
      })
      .catch(() => {
        /* Fallback cards render cleanly if transient read fails. */
      });
    return () => controller.abort();
  }, [language, user?.id]);

  async function saveMood(mood: MoodValue) {
    setMoodBusy(true);
    setMoodError(null);
    setMoodJustSaved(false);
    try {
      const res = await apiClient.selfCare.recordMood(mood);
      setLatestMood(res.checkin);
      setMoodJustSaved(true);
    } catch {
      setMoodError("We couldn’t save your mood check-in right now.");
    } finally {
      setMoodBusy(false);
    }
  }

  if (!data) return null;
  const item = slides[slide];

  return (
    <>
      <Title
        title={t("greeting")}
        description={t("homeSub")}
      />
      <section
        className={`home-carousel tone-${item.tone}`}
        tabIndex={0}
        role="region"
        aria-label={tr("Featured topics")}
        onMouseEnter={() => setPaused(true)}
        onMouseLeave={() => setPaused(false)}
        onFocusCapture={() => setPaused(true)}
        onBlurCapture={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setPaused(false);
        }}
        onKeyDown={(e) => {
          if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
          e.preventDefault();
          if (e.key === "Home") setSlide(0);
          else if (e.key === "End") setSlide(slides.length - 1);
          else setSlide((n) => (n + (e.key === "ArrowRight" ? 1 : -1) + slides.length) % slides.length);
        }}
      >
        <div
          className="home-slide-panel"
          onPointerDown={(e) => {
            if ((e.target as HTMLElement).closest("button,a") || !e.isPrimary) return;
            swipeStart.current = { id: e.pointerId, x: e.clientX, y: e.clientY };
          }}
          onPointerUp={(e) => {
            const start = swipeStart.current;
            swipeStart.current = null;
            if (!start || start.id !== e.pointerId) return;
            const dx = e.clientX - start.x;
            const dy = e.clientY - start.y;
            if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.5) {
              setSlide((n) => (n + (dx < 0 ? 1 : -1) + slides.length) % slides.length);
            }
          }}
          onPointerCancel={() => {
            swipeStart.current = null;
          }}
        >
          {slides.map((s, i) => {
            const active = i === slide;
            return (
              <div
                key={s.label}
                className={`home-slide-frame ${active ? "is-active" : ""}`}
                aria-hidden={!active}
              >
                <div className="home-slide-copy">
                  <span className="home-slide-topic">{tr(s.topic)}</span>
                  <h2>{tr(s.title)}</h2>
                  <p>{tr(s.body)}</p>
                  <Go page={s.page} variant="primary">
                    {tr(s.label)}
                  </Go>
                </div>
                <div className="home-slide-art">
                  <HomeSlideArt kind={s.art} />
                </div>
              </div>
            );
          })}
        </div>
        <div className="home-slide-dots" role="group" aria-label={tr("Choose topic")}>
          {slides.map((s, i) => (
            <button
              key={s.label}
              type="button"
              aria-label={tr(s.topic)}
              aria-current={i === slide ? "true" : undefined}
              onClick={() => setSlide(i)}
            >
              <span />
            </button>
          ))}
        </div>
      </section>
      <div className="feature-columns">
        <Card>
          <h2>{t("moodTitle")}</h2>
          <p>{t("moodSub")}</p>
          <div className="mood-options">
            {(["radiant", "good", "okay", "low", "heavy"] as const).map(
              (m, i) => (
                <button
                  key={m}
                  type="button"
                  className="mood-tile"
                  aria-pressed={latestMood?.mood === m}
                  disabled={moodBusy}
                  onClick={() => void saveMood(m)}
                >
                  <span aria-hidden="true">{["☀", "❀", "◒", "☁", "☂"][i]}</span>
                  <small>{t(m)}</small>
                </button>
              ),
            )}
          </div>
          {moodError && <Alert>{tr(moodError)}</Alert>}
          {(moodJustSaved || latestMood) && (
            <p role="status">
              {moodJustSaved
                ? tr("Mood check-in saved.")
                : `${tr("Latest check-in:")} ${t(latestMood!.mood)}`}
            </p>
          )}
        </Card>
        <Card interactive className="relationship-card">
          <span className="eyebrow">{tr("A moment for you")}</span>
          <h2>{tr("How does your relationship feel?")}</h2>
          <p>
            {tr(
              "Reflect on boundaries and the support you might want. You can skip any question.",
            )}
          </p>
          <Go overlay page="assessment">{t("homeRelationshipCheckin")}</Go>
        </Card>
      </div>
      <section className="feature-section">
        <div className="section-row">
          <h2>{tr("Around the community")}</h2>
          <Go page="posts">{tr("See more")}</Go>
        </div>
        {communityPosts.length > 0 ? (
          <div className="circles-room home-community-posts">
            <div className="circle-thread-list">
              {communityPosts.slice(0, 2).map((post, idx) => {
                const circleIdx = communityCircles.findIndex((c) => c.id === post.circle_id);
                const circle = circleIdx >= 0 ? communityCircles[circleIdx] : null;
                const tone =
                  CIRCLE_TONES[(Math.max(0, circleIdx) + idx) % CIRCLE_TONES.length];
                return (
                  <CirclePostCard
                    key={post.id}
                    post={post}
                    postCircle={circle}
                    tone={tone}
                    myProfileId={user?.publicProfileId ?? null}
                    isGuest={Boolean(user?.isGuest)}
                    showCircleBadge
                    repliesOpen={Boolean(openHomeReplies[post.id])}
                    onToggleReplies={() =>
                      setOpenHomeReplies((prev) => ({
                        ...prev,
                        [post.id]: !prev[post.id],
                      }))
                    }
                    onPostUpdated={(updater) =>
                      setCommunityPosts((prev) =>
                        prev.map((item) => (item.id === post.id ? updater(item) : item)),
                      )
                    }
                    onError={(msg) => setMoodError(msg)}
                  />
                );
              })}
            </div>
          </div>
        ) : (
          <Card>
            <p className="quiet-note">
              {tr("Community stories from sisters across every circle will appear here.")}
            </p>
            <div className="action-row">
              <Go page="posts">{tr("See more")}</Go>
              <Go page="circles" variant="secondary">
                {t("circles")}
              </Go>
            </div>
          </Card>
        )}
      </section>
      <section className="feature-section">
        <div className="section-row">
          <h2>{t("healthReading")}</h2>
          <Go page="reading">{tr("View all")}</Go>
        </div>
        {eduItems.length === 0 ? (
          <Empty>{tr("No professional reading posts are published yet.")}</Empty>
        ) : (
          <div className="reading-grid">
            {eduItems.slice(0, 3).map((e, i) => (
              <Card interactive key={e.id} className="reading-card">
                <div className="reading-card-art">
                  <ReadingIllustration kind={readingArtKind(e.tags, i)} />
                </div>
                <div className="reading-card-body">
                  <span className="eyebrow">
                    {tr.label(e.media_type)} · {e.author_pseudonym} ({tr.label(e.author_specialty)})
                  </span>
                  <h3>{e.title.text}</h3>
                  <p>{(e.summary.text || e.body.text).slice(0, 140)}…</p>
                  <Go overlay page="guide" id={e.id}>
                    {tr("Read more")}
                  </Go>
                </div>
              </Card>
            ))}
          </div>
        )}
        <Notice>
          {tr(
            "Posts are written by verified professionals and reviewed before publication. They are informational, not a personal medical diagnosis.",
          )}
        </Notice>
      </section>
    </>
  );
}

export function GuidesFeature({ page, id }: { page: string; id?: string }) {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { data, t } = useFeatures();
  const { user } = useAuth();
  const [query, setQuery] = useState(""),
    [category, setCategory] = useState("all"),
    [topicTag, setTopicTag] = useState("all"),
    [mediaType, setMediaType] = useState("all");
  const [items, setItems] = useState<ResourceItem[]>([]);
  const [educational, setEducational] = useState<EducationalItem[]>([]);
  const [bookmarkedIds, setBookmarkedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [bookmarkBusy, setBookmarkBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.resources.list({ lang: language }, { signal });
      if (signal?.aborted) return;
      setItems(res.items);
      setEducational(res.educational);
      setBookmarkedIds(res.bookmarkedIds);
    } catch {
      if (!signal?.aborted) setError("Resources could not be loaded.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [language]);

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      if (!controller.signal.aborted) void load(controller.signal);
    });
    return () => controller.abort();
  }, [load, user?.id]);

  async function toggleBookmark(resourceId: string) {
    setBookmarkBusy(true);
    setError(null);
    try {
      const res = await apiClient.resources.toggleBookmark(resourceId);
      setBookmarkedIds((prev) =>
        res.bookmarked
          ? Array.from(new Set([...prev, resourceId]))
          : prev.filter((item) => item !== resourceId),
      );
    } catch {
      setError("Bookmark could not be updated.");
    } finally {
      setBookmarkBusy(false);
    }
  }

  if (!data) return null;

  if (page === "guide") {
    if (loading && !items.length && !educational.length) {
      return <Skeleton label={tr("Loading your space…")} />;
    }
    const resource = items.find(
      (r) =>
        r.id === id ||
        r.external_ref === id ||
        (id === "ewla" && r.title.text.toLowerCase().includes("ewla")),
    );
    const edu = educational.find((e) => e.id === id);
    const staticFallback =
      !resource && !edu ? fallbackResources.find((r) => r.id === id) : undefined;

    if (!resource && !edu && !staticFallback) {
      return (
        <Empty>
          {tr("This guide is unavailable.")}{" "}
          <Go page="guidelines">{tr("Return to guidelines")}</Go>
        </Empty>
      );
    }

    if (staticFallback) {
      return (
        <div className="guide-detail-shell">
          <div className="guide-detail-topbar">
            <Go page="guidelines">{tr("All guidelines")}</Go>
          </div>
          <Card className="guide-detail-header">
            <div className="guide-badge-row">
              <span className="guide-category-pill guide-cat-other">
                <GuideCategoryIcon category="other" />
                <span>{tr("Guide summary")}</span>
              </span>
              <span className="guide-kind-tag">{tr("Overview")}</span>
            </div>
            <h1>{t(staticFallback.title)}</h1>
            <p className="guide-detail-meta">
              {tr("Source")}: {staticFallback.publisher}
            </p>
            <p className="guide-summary-banner">
              {tr(
                "This is a quick summary in Adey. Open the full official guide below for complete details.",
              )}
            </p>
          </Card>
          <Card className="reading-detail">
            <div className="action-row">
              <h2>{tr("Summary")}</h2>
              <ListenButton text={`${t(staticFallback.title)}. ${t(staticFallback.body)}`} />
            </div>
            <p>{t(staticFallback.body)}</p>
            <div className="guide-source-cta">
              <div>
                <strong>{tr("Full official guide")}</strong>
                <p className="field-hint">
                  {tr("Opens the verified external resource in a new tab.")}
                </p>
              </div>
              <a
                className="button button-primary"
                href={staticFallback.url}
                target="_blank"
                rel="noopener noreferrer"
                referrerPolicy="no-referrer"
              >
                {tr("Read full guide")}
                <Icon name="arrow" />
              </a>
            </div>
          </Card>
        </div>
      );
    }

    const title = resource ? resource.title.text : edu!.title.text;
    const body = resource ? resource.body.text : edu!.body.text;
    const reviewWarning =
      resource?.title.review_warning ||
      resource?.body.review_warning ||
      edu?.title.review_warning ||
      edu?.body.review_warning;
    const subtitle = resource
      ? resource.source_provenance
      : [
          edu!.author_pseudonym,
          tr.label(edu!.author_specialty),
          edu!.organization_name,
        ]
          .filter(Boolean)
          .join(" · ");
    const isBookmarked = resource ? bookmarkedIds.includes(resource.id) : false;
    const detailCat = resource ? resource.category : "health";
    const validLinks = (resource?.external_links ?? []).filter(
      (lnk): lnk is { label?: string; url: string } =>
        typeof lnk.url === "string" && lnk.url.startsWith("https://"),
    );

    return (
      <div className="guide-detail-shell">
        <div className="guide-detail-topbar">
          <Go page={edu ? "reading" : "guidelines"}>
            {edu ? tr("All reading") : tr("All guidelines")}
          </Go>
          {resource && (
            <Button
              variant={isBookmarked ? "secondary" : "primary"}
              loading={bookmarkBusy}
              onClick={() => void toggleBookmark(resource.id)}
            >
              <Icon name="book" />
              {isBookmarked ? tr("Saved · Remove") : tr("Save for later")}
            </Button>
          )}
        </div>
        {error && <Alert>{tr(error)}</Alert>}
        {reviewWarning && <Notice>{reviewWarning}</Notice>}
        <Card className="guide-detail-header">
          <div className="guide-badge-row">
            <span className={`guide-category-pill guide-cat-${categoryStyleKey(detailCat)}`}>
              <GuideCategoryIcon category={detailCat} />
              <span>
                {resource
                  ? tr.label(normalizeCategory(resource.category))
                  : tr.label(edu!.media_type)}
              </span>
            </span>
            <span className="guide-kind-tag">
              {resource ? tr("Summary & overview") : tr("Professional reading")}
            </span>
          </div>
          <div className="feature-title-row">
            <h1>{title}</h1>
            <PageGuideButton key="guide" page="guide" />
          </div>
          {subtitle && (
            <p className="guide-detail-meta">
              {resource ? `${tr("Source")}: ${subtitle}` : subtitle}
            </p>
          )}
          {resource && (
            <p className="guide-summary-banner">
              {tr(
                "This page is a brief overview to help you find what you need quickly. Use the full guide button or support contacts below for complete details.",
              )}
            </p>
          )}
        </Card>
        <Card className={`reading-detail ${edu ? "reading-detail-has-art" : ""}`}>
          {edu && (
            <div className="reading-detail-art-wrap">
              <ReadingIllustration
                kind={readingArtKind(edu.tags)}
                className="reading-detail-art"
              />
            </div>
          )}
          <div className="reading-detail-body">
            <div className="action-row">
              <h2>{resource ? tr("Overview & summary") : tr("Article")}</h2>
              <ListenButton text={`${title}. ${body}`} />
            </div>
            {body.split(/\n{2,}/u).map((para, idx) => (
              <p key={idx}>{para}</p>
            ))}
            {(validLinks.length > 0 ||
              Boolean(edu?.media_url && edu.media_url.startsWith("https://"))) && (
              <div className="guide-source-cta">
                <div>
                  <strong>
                    {resource
                      ? tr("Read the full official guide")
                      : tr("Open linked resource")}
                  </strong>
                  <p className="field-hint">
                    {tr("Opens the verified source in a new tab.")}
                  </p>
                </div>
                <div className="action-row">
                  {validLinks.map((lnk, idx) => (
                    <a
                      key={idx}
                      className="button button-primary"
                      href={lnk.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      referrerPolicy="no-referrer"
                    >
                      {typeof lnk.label === "string" && lnk.label
                        ? tr(lnk.label.replace(/\s*↗$/u, ""))
                        : tr("Read full guide")}
                      <Icon name="arrow" />
                    </a>
                  ))}
                  {edu?.media_url && edu.media_url.startsWith("https://") && (
                    <a
                      className="button button-primary"
                      href={edu.media_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      referrerPolicy="no-referrer"
                    >
                      {tr("Open full source")}
                      <Icon name="arrow" />
                    </a>
                  )}
                </div>
              </div>
            )}
            {resource?.last_verified_at && (
              <p className="field-hint">
                {tr("Last verified")}:{" "}
                {new Date(resource.last_verified_at).toLocaleDateString(tr.locale)}
              </p>
            )}
          </div>
        </Card>
        {resource?.contacts && resource.contacts.length > 0 && (
          <Card className="guide-contacts-card">
            <h2>{tr("Direct support contacts")}</h2>
            <p className="field-hint">
              {tr("Tap a number below to open your phone dialer when it is safe.")}
            </p>
            <div className="action-row">
              {resource.contacts.map((c, idx) => {
                const label = typeof c.label === "string" ? tr(c.label) : tr("Support line");
                const num = typeof c.number === "string" ? c.number : "";
                if (!num) return null;
                return (
                  <a
                    key={idx}
                    className="button button-secondary"
                    href={`tel:${num.replace(/[^\d+]/gu, "")}`}
                  >
                    <strong>{label}:</strong> {num}
                  </a>
                );
              })}
            </div>
          </Card>
        )}
      </div>
    );
  }

  if (page === "reading") {
    const baseTopics = ["all", "body", "mind", "relationships", "life"];
    const extraTags = Array.from(
      new Set(
        educational
          .flatMap((e) => e.tags)
          .filter((tag) => tag && !baseTopics.includes(tag)),
      ),
    );
    const topicOptions = [...baseTopics, ...extraTags];
    const needle = query.trim().toLowerCase();
    const filteredReading = educational.filter((e) => {
      const matchesTopic = topicTag === "all" || e.tags.includes(topicTag);
      const matchesMedia = mediaType === "all" || e.media_type === mediaType;
      const matchesQuery =
        !needle ||
        `${e.title.text} ${e.summary.text} ${e.body.text} ${e.author_pseudonym} ${e.author_specialty} ${e.organization_name ?? ""} ${e.tags.join(" ")}`
          .toLowerCase()
          .includes(needle);
      return matchesTopic && matchesMedia && matchesQuery;
    });

    return (
      <>
        <Title
          title={t("healthReading")}
          description={tr(
            "Articles, blogs, and reflections published by verified professionals.",
          )}
        />
        {error && <Alert>{tr(error)}</Alert>}
        <div className="filter-row">
          <label className="field">
            {tr("Search reading")}
            <input
              className="input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={tr("Search posts, topics, or authors…")}
            />
          </label>
          <label className="field">
            {tr("Content type")}
            <select
              className="input"
              value={mediaType}
              onChange={(e) => setMediaType(e.target.value)}
            >
              <option value="all">{tr("All types")}</option>
              <option value="blog">{tr("Blog")}</option>
              <option value="article">{tr("Article")}</option>
              <option value="guide">{tr("Guide")}</option>
              <option value="video_link">{tr("Video link")}</option>
            </select>
          </label>
        </div>
        <div className="reading-topic-chips" role="group" aria-label={tr("Topic")}>
          {topicOptions.map((tag) => (
            <button
              key={tag}
              type="button"
              aria-pressed={topicTag === tag}
              onClick={() => setTopicTag(tag)}
            >
              {tr.label(tag)}
            </button>
          ))}
        </div>
        {loading && !educational.length ? (
          <Skeleton label={tr("Loading your space…")} />
        ) : filteredReading.length === 0 ? (
          <div className="support-empty-fallback">
            <Empty>{tr("No reading posts match your search.")}</Empty>
            {(query || topicTag !== "all" || mediaType !== "all") && (
              <Button
                variant="secondary"
                onClick={() => {
                  setQuery("");
                  setTopicTag("all");
                  setMediaType("all");
                }}
              >
                {tr("Clear filters")}
              </Button>
            )}
          </div>
        ) : (
          <div className="reading-grid">
            {filteredReading.map((e, i) => (
              <Card interactive key={e.id} className="reading-card">
                <div className="reading-card-art">
                  <ReadingIllustration kind={readingArtKind(e.tags, i)} />
                </div>
                <div className="reading-card-body">
                  <span className="eyebrow">
                    {tr.label(e.media_type)} · {e.author_pseudonym} ({tr.label(e.author_specialty)})
                  </span>
                  <h2>{e.title.text}</h2>
                  <p>{(e.summary.text || e.body.text).slice(0, 160)}…</p>
                  <Go overlay page="guide" id={e.id}>
                    {tr("Read more")}
                  </Go>
                </div>
              </Card>
            ))}
          </div>
        )}
        <Notice>
          {tr(
            "Posts are written by verified professionals and reviewed before publication. They are informational, not a personal medical diagnosis.",
          )}
        </Notice>
      </>
    );
  }

  const combined = items.map((r) => ({
    id: r.id,
    title: r.title.text,
    body: r.summary.text || r.body.text,
    category: r.category,
    publisher: r.source_provenance,
    isResource: true,
  }));

  const needle = query.trim().toLowerCase();
  const filtered = combined.filter(
    (r) =>
      (category === "all" || r.category === category) &&
      (!needle || `${r.title} ${r.body}`.toLowerCase().includes(needle)) &&
      (page !== "saved" || (r.isResource && bookmarkedIds.includes(r.id))),
  );

  return (
    <>
      <Title
        title={page === "saved" ? t("savedPosts") : t("guidelines")}
        description={tr(
          "Reliable starting points for health, relationships, rights, and digital safety.",
        )}
      >
        {page === "saved" ? (
          <ButtonLink href={route("guidelines")} variant="secondary">
            {tr("All guidelines")}
          </ButtonLink>
        ) : (
          <ButtonLink href={route("saved")} variant="secondary">
            <Icon name="book" />
            {tr("Saved guidelines")}
            {bookmarkedIds.length > 0 ? ` (${bookmarkedIds.length})` : ""}
          </ButtonLink>
        )}
      </Title>
      {error && <Alert>{tr(error)}</Alert>}
      <div className="filter-row">
        <label className="field">
          {tr("Search resources")}
          <input
            className="input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={tr("Search by topic")}
          />
        </label>
      </div>
      <div className="reading-topic-chips" role="group" aria-label={tr("Categories")}>
        {[
          "all",
          "emergency_contact",
          "legal",
          "health",
          "emotional",
          "social",
          "financial",
          "other",
        ].map((c) => (
          <button
            key={c}
            type="button"
            aria-pressed={category === c}
            onClick={() => setCategory(c)}
          >
            <GuideCategoryIcon category={c} size={14} />
            <span>{tr.label(normalizeCategory(c))}</span>
          </button>
        ))}
      </div>
      {loading && !combined.length ? (
        <Skeleton label={tr("Loading your space…")} />
      ) : (
        <div className="reading-grid">
          {filtered.map((r) => {
            const catKey = categoryStyleKey(r.category);
            const saved = bookmarkedIds.includes(r.id);
            return (
              <Card interactive key={r.id} className="guide-card">
                <div className="guide-card-head">
                  <span className={`guide-category-pill guide-cat-${catKey}`}>
                    <GuideCategoryIcon category={r.category} />
                    <span>{tr.label(normalizeCategory(r.category))}</span>
                  </span>
                  {saved && <span className="guide-kind-tag">{tr("Saved")}</span>}
                </div>
                <h2>{r.title}</h2>
                <p className="guide-card-excerpt">{r.body.slice(0, 155)}…</p>
                {page === "saved" && r.isResource ? (
                  <div className="action-row">
                    <Go overlay page="guide" id={r.id}>
                      {tr("Open summary")}
                    </Go>
                    <Button
                      variant="quiet"
                      loading={bookmarkBusy}
                      onClick={() => void toggleBookmark(r.id)}
                    >
                      {tr("Remove bookmark")}
                    </Button>
                  </div>
                ) : (
                  <div className="guide-card-footer">
                    <Go overlay page="guide" id={r.id}>
                      {tr("Open summary")}
                    </Go>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
      {page === "saved" &&
        data.posts
          .filter((p) => p.saved && !p.hidden)
          .map((p) => (
            <Card interactive key={p.id}>
              <span className="eyebrow">{tr("Saved circle conversation")}</span>
              <h2>
                {p.id.startsWith("sample-")
                  ? t(`p${p.circle + 1}title`)
                  : p.title}
              </h2>
              <p>{p.body}</p>
              <div className="action-row">
                <Go overlay page="circle" id={String(p.circle)}>
                  {tr("Open conversation and replies")}
                </Go>
                <Act
                  command={{ type: "postAction", postId: p.id, action: "save" }}
                >
                  {tr("Remove saved post")}
                </Act>
              </div>
            </Card>
          ))}
      {!loading &&
        !filtered.length &&
        !(page === "saved" && data.posts.some((p) => p.saved && !p.hidden)) && (
          <Empty>{tr("No resources match your selection.")}</Empty>
        )}
      <Card className="feature-section">
        <h2>{tr("Help and referrals")}</h2>
        <p>
          {tr(
            "Find support services near you, explore emergency lines, or submit an assistance request.",
          )}
        </p>
        <div className="action-row">
          <Go page="support">{tr("Find support")}</Go>
          <Go page="ask">{t("ask")}</Go>
        </div>
      </Card>
    </>
  );
}

export function AssessmentFeature() {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { t } = useFeatures();
  const { user } = useAuth();
  const [bundle, setBundle] = useState<AssessmentBundleResponse | null>(null);
  const [mode, setMode] = useState<"full" | "quick">("full");
  const [step, setStep] = useState(0);
  const [contextRelation, setContextRelation] =
    useState<AssessmentContextRelation>("unspecified");
  const [answers, setAnswers] = useState<Record<string, AssessmentFrequency>>({});
  const [saveReflection, setSaveReflection] = useState(false);
  const [result, setResult] = useState<AssessmentEvaluateResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [consentPrompt, setConsentPrompt] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const next = await apiClient.assessment.get(language, { signal });
      if (signal?.aborted) return;
      setBundle(next);
    } catch {
      if (!signal?.aborted) setError("Self-assessment could not be loaded.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [language]);

  useEffect(() => {
    const controller = new AbortController();
    queueMicrotask(() => {
      if (!controller.signal.aborted) void load(controller.signal);
    });
    return () => controller.abort();
  }, [load, user?.id]);

  const allQuestions = bundle?.template.questions ?? [];
  const quickQuestions = allQuestions.filter((q) => q.quick_checkin);
  const activeQuestions =
    mode === "quick" && quickQuestions.length > 0 ? quickQuestions : allQuestions;
  const pageSize = mode === "quick" ? 4 : 2;
  const totalSteps = Math.max(1, Math.ceil(activeQuestions.length / pageSize));
  const safeStep = Math.min(step, totalSteps - 1);
  const stepQuestions = activeQuestions.slice(
    safeStep * pageSize,
    safeStep * pageSize + pageSize,
  );
  const answeredCount = activeQuestions.filter((q) => answers[q.id] !== undefined).length;
  const progressPct =
    activeQuestions.length > 0
      ? Math.round(((safeStep + 1) / totalSteps) * 100)
      : 100;

  async function evaluate(forceSave = saveReflection) {
    if (!bundle) return;
    const payload: AssessmentAnswer[] = activeQuestions
      .filter((q) => answers[q.id] !== undefined)
      .map((q) => ({
        question_id: q.id,
        frequency: answers[q.id],
      }));
    if (payload.length === 0) {
      setError("Please respond to at least one question (or choose Skip / N/A) before reflecting.");
      return;
    }

    setSubmitting(true);
    setError(null);
    setConsentPrompt(false);
    try {
      const res = await apiClient.assessment.evaluate(payload, forceSave, language, {
        contextRelation,
      });
      setResult(res);
      if (res.saved) {
        await load();
      }
    } catch (e) {
      if (e instanceof ApiError && e.code === "consent_required") {
        setConsentPrompt(true);
      } else {
        setError("Reflection could not be evaluated.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function grantSaveAndRetry() {
    setSubmitting(true);
    setError(null);
    try {
      await apiClient.consents.set("self_assessment_save", true);
      setConsentPrompt(false);
      await evaluate(true);
    } catch {
      setError("Consent could not be updated.");
      setSubmitting(false);
    }
  }

  async function removeSaved(recordId: string) {
    setError(null);
    try {
      await apiClient.assessment.deleteHistory(recordId);
      setBundle((prev) =>
        prev ? { ...prev, history: prev.history.filter((h) => h.id !== recordId) } : prev,
      );
    } catch {
      setError("Saved reflection could not be removed.");
    }
  }

  function resetReflection() {
    setAnswers({});
    setStep(0);
    setResult(null);
    setError(null);
    setConsentPrompt(false);
  }

  return (
    <>
      <Title title={bundle?.template.title.text || t("assessment")} />
      <Notice>{bundle?.template.disclaimer.text || t("checkNote")}</Notice>
      {bundle?.template.disclaimer.review_warning && (
        <Notice>{bundle.template.disclaimer.review_warning}</Notice>
      )}
      {error && <Alert>{tr(error)}</Alert>}
      {loading && !bundle ? (
        <Skeleton label={tr("Loading your space…")} />
      ) : bundle ? (
        <>
          <Card className="feature-section assessment-controls-card">
            <div className="assessment-mode-bar">
              <div>
                <strong>{tr("Choose your pace")}</strong>
                <p className="field-hint">
                  {tr(
                    "Nothing is saved unless you choose Save below. Answer only what feels comfortable.",
                  )}
                </p>
              </div>
              {quickQuestions.length > 0 && (
                <div className="choice-row" role="group" aria-label={tr("Reflection length")}>
                  <Button
                    type="button"
                    variant={mode === "full" ? "primary" : "secondary"}
                    onClick={() => {
                      setMode("full");
                      setStep(0);
                    }}
                  >
                    {tr("Full reflection")} ({allQuestions.length})
                  </Button>
                  <Button
                    type="button"
                    variant={mode === "quick" ? "primary" : "secondary"}
                    onClick={() => {
                      setMode("quick");
                      setStep(0);
                    }}
                  >
                    {tr("Quick check-in")} ({quickQuestions.length})
                  </Button>
                </div>
              )}
            </div>
            <div className="assessment-context-row">
              <span className="field-hint">{tr("Who are you reflecting on? (optional)")}</span>
              <div className="choice-row">
                {(
                  [
                    ["unspecified", "Prefer not to say"],
                    ["partner", "Partner or spouse"],
                    ["family", "Family or household"],
                    ["other", "Someone else"],
                  ] as const
                ).map(([value, labelText]) => (
                  <label key={value}>
                    <input
                      type="radio"
                      name="context_relation"
                      value={value}
                      checked={contextRelation === value}
                      onChange={() => setContextRelation(value)}
                    />
                    {tr(labelText)}
                  </label>
                ))}
              </div>
            </div>
          </Card>

          <form
            className="feature-form"
            onSubmit={(event) => {
              event.preventDefault();
              void evaluate();
            }}
          >
            <div className="assessment-step-meta">
              <span>
                {tr("Step")} {safeStep + 1} / {totalSteps}
                {stepQuestions[0]?.domain_label?.text
                  ? ` · ${stepQuestions[0].domain_label.text}`
                  : ""}
              </span>
              <span>
                {answeredCount} / {activeQuestions.length} {tr("answered")}
              </span>
            </div>
            <div className="assessment-progress" aria-hidden="true">
              <div
                className="assessment-progress-fill"
                style={{ width: `${progressPct}%` }}
              />
            </div>

            {stepQuestions.map((q) => {
              const qNumber = activeQuestions.findIndex((item) => item.id === q.id) + 1;
              return (
                <fieldset className="question-card" key={q.id}>
                  <legend>
                    {qNumber}. {q.prompt.text}
                  </legend>
                  {q.domain_label?.text && (
                    <span className="assessment-domain-chip">{q.domain_label.text}</span>
                  )}
                  {q.help_text?.text && (
                    <p className="field-hint question-help">{q.help_text.text}</p>
                  )}
                  <div className="choice-row">
                    {(["never", "sometimes", "often", "skipped"] as const).map((freq) => (
                      <label key={freq}>
                        <input
                          type="radio"
                          name={q.id}
                          value={freq}
                          checked={answers[q.id] === freq}
                          onChange={() => {
                            setError(null);
                            setAnswers((prev) => ({ ...prev, [q.id]: freq }));
                          }}
                        />
                        {tr.label(freq)}
                      </label>
                    ))}
                  </div>
                </fieldset>
              );
            })}

            {safeStep === totalSteps - 1 && (
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={saveReflection}
                  onChange={(e) => setSaveReflection(e.target.checked)}
                />
                {tr("Save this reflection privately to my account (optional)")}
              </label>
            )}

            <div className="action-row">
              {safeStep > 0 && (
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setStep((s) => Math.max(0, s - 1))}
                >
                  {tr("Back")}
                </Button>
              )}
              {safeStep < totalSteps - 1 ? (
                <>
                  <Button
                    type="button"
                    onClick={() => setStep((s) => Math.min(totalSteps - 1, s + 1))}
                  >
                    {tr("Next")}
                  </Button>
                  {answeredCount > 0 && (
                    <Button type="submit" variant="quiet" loading={submitting}>
                      {tr("Reflect on answered items now")}
                    </Button>
                  )}
                </>
              ) : (
                <Button type="submit" loading={submitting}>
                  {tr("Reflect on my answers")}
                </Button>
              )}
              <Go page="emergency" variant="quiet">
                {tr("Need safety support now?")}
              </Go>
            </div>
          </form>

          {consentPrompt && (
            <Card className="feature-section">
              <h2>{tr("Permission needed to save reflections")}</h2>
              <p>
                {tr(
                  "Reflections stay stateless by default. Allow saving self-assessment reflections if you want to keep a private history.",
                )}
              </p>
              <div className="action-row">
                <Button loading={submitting} onClick={() => void grantSaveAndRetry()}>
                  {tr("Allow saving & retry")}
                </Button>
                <Button
                  variant="secondary"
                  disabled={submitting}
                  onClick={() => {
                    setSaveReflection(false);
                    setConsentPrompt(false);
                    void evaluate(false);
                  }}
                >
                  {tr("Reflect without saving")}
                </Button>
              </div>
            </Card>
          )}
          {result && (
            <Card className="feature-section">
              <span className="eyebrow">{tr.label(result.reflection_band)}</span>
              <h2>{tr("You can choose what comes next.")}</h2>
              {result.critical_trigger && (
                <Notice>
                  {tr(
                    "Because you noted fear, threats, or physical harm, we placed discreet safety and support options first.",
                  )}
                </Notice>
              )}
              <p>{result.guidance.text}</p>
              {result.flagged_domains && result.flagged_domains.length > 0 && (
                <div className="assessment-domain-tags">
                  <span className="field-hint">{tr("Areas that stood out:")}</span>
                  <div className="action-row">
                    {result.flagged_domains.map((dom) => (
                      <span className="assessment-domain-chip" key={dom}>
                        {tr.label(dom)}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {result.recommendations && result.recommendations.length > 0 && (
                <div className="assessment-rec-grid">
                  {result.recommendations.map((rec) => (
                    <Card key={rec.key} className="assessment-rec-card">
                      <strong>{rec.title.text}</strong>
                      <p className="field-hint">{rec.description.text}</p>
                      <Go page={rec.page}>{tr("Open")}</Go>
                    </Card>
                  ))}
                </div>
              )}
              <p className="field-hint">{result.support_note}</p>
              <Notice>{result.disclaimer.text}</Notice>
              <div className="action-row">
                <Go page="support">{tr("Explore support")}</Go>
                <Go page="guidelines">{tr("Guidelines & help")}</Go>
                <Button type="button" variant="quiet" onClick={resetReflection}>
                  {tr("Start another reflection")}
                </Button>
              </div>
            </Card>
          )}
          {bundle.history.length > 0 && (
            <section className="feature-section">
              <h2>{tr("Saved reflections")}</h2>
              <div className="settings-list">
                {bundle.history.map((h) => (
                  <Card key={h.id}>
                    <div className="section-row">
                      <div>
                        <strong>{tr.label(h.reflection_band)}</strong>
                        <p className="field-hint">
                          {new Date(h.created_at).toLocaleString(tr.locale)} · {h.answers.length}{" "}
                          {tr("responses")} · {h.template_version}
                        </p>
                        {h.flagged_domains && h.flagged_domains.length > 0 && (
                          <div className="assessment-domain-tags">
                            {h.flagged_domains.map((dom) => (
                              <span className="assessment-domain-chip" key={dom}>
                                {tr.label(dom)}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                      <Button variant="quiet" onClick={() => void removeSaved(h.id)}>
                        {tr("Delete")}
                      </Button>
                    </div>
                  </Card>
                ))}
              </div>
            </section>
          )}
        </>
      ) : null}
    </>
  );
}
