"use client";
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import Link from "next/link";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { useLanguage, useUiTranslation } from "@/context/LocaleContext";
import { apiClient, ApiError } from "@/lib/api-client";
import { Card } from "@/components/ui/card";
import { Button, ButtonLink } from "@/components/ui/button";
import { Icon } from "@/components/ui/icon";
import { Alert } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { PageGuideButton } from "@/components/protected/page-guide";
import {
  Empty,
  Field,
  Go,
  Notice,
  Title,
  route,
  value,
} from "@/components/features/shared";
import { useFeatures } from "@/components/features/feature-provider";
import type {
  CircleItem,
  ConversationItem,
  ForumCommentItem,
  ForumPostItem,
  PrivateMessageItem,
  PublicProfileView,
} from "@/types/phase3";

const UUID_RE = /^[a-f0-9-]{36}$/iu;
const REPORT_REASONS = [
  "harassment",
  "doxxing_pii",
  "harmful_advice",
  "self_harm_crisis",
  "spam",
  "other",
] as const;

function resolveErrorCode(error: unknown): string {
  if (error instanceof ApiError) {
    const mapped: Record<string, string> = {
      sign_in_required: "Please sign in with a registered account to continue.",
      professional_unsolicited_dm_forbidden:
        "Verified professionals cannot start unsolicited private conversations.",
      self_conversation: "You cannot start a conversation with yourself.",
      forbidden: "You do not have permission for this action.",
      not_found: "This item was not found or is no longer available.",
      invalid_request: "Check your input and try again.",
      try_later: "Too many requests. Please wait a moment and try again.",
    };
    return mapped[error.code] ?? "We couldn’t complete that community request.";
  }
  return "We couldn’t complete that community request.";
}

export function ConnectionState({
  error,
  refresh,
}: {
  error: string | null;
  refresh: () => Promise<void>;
}) {
  const tr = useUiTranslation();
  return error ? (
    <Alert>
      <span>{tr(error)}</span>
      <Button variant="quiet" onClick={() => void refresh()}>
        {tr("Try again")}
      </Button>
    </Alert>
  ) : null;
}

function PublishForm({
  children,
  label,
  busy,
  submit,
  consent,
}: {
  children: ReactNode;
  label: string;
  busy: boolean;
  submit: (form: FormData) => Promise<boolean>;
  consent: string;
}) {
  const tr = useUiTranslation();
  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    if (await submit(new FormData(form))) form.reset();
  }
  return (
    <form className="feature-form" onSubmit={send}>
      <fieldset disabled={busy}>
        {children}
        <label className="check-label">
          <input type="checkbox" required />
          {tr(consent)}
        </label>
        <Button loading={busy} type="submit">
          {label}
        </Button>
      </fieldset>
    </form>
  );
}

function MemberProfileView({ id }: { id?: string }) {
  const tr = useUiTranslation();
  const router = useRouter();
  const { user } = useAuth();
  const [profile, setProfile] = useState<PublicProfileView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const loading = profile === null && !error;

  const load = useCallback(async () => {
    if (!id || !UUID_RE.test(id)) {
      setError("Member profile not found.");
      return;
    }
    try {
      const res = await apiClient.profiles.get(id);
      setProfile(res.profile);
      setError(null);
    } catch (e) {
      setError(resolveErrorCode(e));
    }
  }, [id]);

  useEffect(() => {
    let cancelled = false;
    queueMicrotask(() => {
      if (!cancelled) void load();
    });
    return () => {
      cancelled = true;
    };
  }, [load]);

  if (loading) return <Skeleton label={tr("Loading your space…")} />;
  if (!profile) {
    return (
      <>
        <ConnectionState error={error} refresh={load} />
        <Go page="circles">{tr("Back to circles")}</Go>
      </>
    );
  }

  const isMe = user?.publicProfileId === profile.id;

  return (
    <>
      <ConnectionState error={error} refresh={load} />
      <Go page="circles">{tr("Back to circles")}</Go>
      <Title
        title={`@${profile.pseudonym_handle}`}
        description={
          profile.verified_professional_specialty
            ? `${tr("Verified professional")} · ${profile.verified_professional_specialty}`
            : tr("Pseudonymous community member")
        }
      />
      <Card>
        {profile.bio && <p>{profile.bio}</p>}
        <p className="field-hint">
          {tr(
            "Private conversations begin with a request. The other person must accept before messages can be exchanged.",
          )}
        </p>
        {!isMe && !user?.isGuest && (
          <div className="action-row">
            <Button
              disabled={busy || blocked}
              onClick={async () => {
                setBusy(true);
                setError(null);
                try {
                  const res = await apiClient.messages.start(profile.id);
                  router.push(route("conversation", res.conversation.id));
                } catch (e) {
                  setError(resolveErrorCode(e));
                } finally {
                  setBusy(false);
                }
              }}
            >
              {tr("Request a private conversation")}
            </Button>
            <Button
              variant="secondary"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                setError(null);
                try {
                  const res = blocked
                    ? await apiClient.profiles.unblock(profile.id)
                    : await apiClient.profiles.block(profile.id);
                  setBlocked(res.blocked);
                } catch (e) {
                  setError(resolveErrorCode(e));
                } finally {
                  setBusy(false);
                }
              }}
            >
              {blocked ? tr("Unblock person") : tr("Block person")}
            </Button>
          </div>
        )}
      </Card>
    </>
  );
}

export const CIRCLE_TONES = ["pink", "green", "lilac", "yellow"] as const;
export type CircleTone = (typeof CIRCLE_TONES)[number];

export function FlowerAvatar({ tone = "pink" }: { tone?: CircleTone }) {
  return (
    <span className={`circle-flower-avatar ${tone}`} aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
        <path d="M12 7.5a2.4 2.4 0 1 1 2.2-3.4 2.4 2.4 0 1 1 3.5 3.5 2.4 2.4 0 1 1-1.3 4.4 2.4 2.4 0 1 1-4.4 2 2.4 2.4 0 1 1-4.4-2 2.4 2.4 0 1 1-1.3-4.4 2.4 2.4 0 1 1 3.5-3.5A2.4 2.4 0 1 1 12 7.5Z" />
        <circle cx="12" cy="12" r="2.2" />
      </svg>
    </span>
  );
}

function PostReplies({
  post,
  open,
  isMember,
  myProfileId,
  tone,
  onReplyAdded,
  onReplyDeleted,
  onError,
}: {
  post: ForumPostItem;
  open: boolean;
  isMember: boolean;
  myProfileId: string | null;
  tone: CircleTone;
  onReplyAdded: () => void;
  onReplyDeleted: () => void;
  onError: (msg: string) => void;
}) {
  const tr = useUiTranslation();
  const [comments, setComments] = useState<ForumCommentItem[] | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open || comments !== null) return;
    let cancelled = false;
    apiClient.posts
      .comments(post.id)
      .then((res) => {
        if (!cancelled) setComments(res.comments);
      })
      .catch((e) => {
        if (!cancelled) onError(resolveErrorCode(e));
      });
    return () => {
      cancelled = true;
    };
  }, [open, comments, post.id, onError]);

  if (!open) return null;

  return (
    <div id={`circle-replies-${post.id}`} className="inline-replies">
      {comments === null ? (
        <Skeleton label={tr("Loading your space…")} />
      ) : (
        <>
          {comments.length === 0 && (
            <p className="inline-note">{tr("No replies yet. Be the first to respond kindly.")}</p>
          )}
          {comments.map((reply) => (
            <article className="comment" key={reply.id}>
              <div className="comment-head">
                <div className="comment-author-wrap">
                  <FlowerAvatar tone={tone} />
                  <div>
                    <Link
                      href={route("member", reply.author.profile_id)}
                      className="circle-author-link"
                    >
                      {reply.author.profile_id === myProfileId
                        ? tr("You")
                        : `@${reply.author.pseudonym_handle}`}
                    </Link>
                    {reply.author.verified_professional_specialty && (
                      <span className="circle-pro-badge">
                        {tr("Verified professional")}
                      </span>
                    )}
                  </div>
                </div>
                {reply.author.profile_id === myProfileId && (
                  <Button
                    variant="quiet"
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true);
                      try {
                        await apiClient.posts.deleteComment(post.id, reply.id);
                        setComments((prev) =>
                          prev ? prev.filter((item) => item.id !== reply.id) : prev,
                        );
                        onReplyDeleted();
                      } catch (e) {
                        onError(resolveErrorCode(e));
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {tr("Delete")}
                  </Button>
                )}
              </div>
              <p className="preserve-lines">{reply.body}</p>
            </article>
          ))}
          {isMember && (
            <PublishForm
              busy={busy}
              label={tr("Reply")}
              consent="My reply will be visible to signed-in members."
              submit={async (f) => {
                setBusy(true);
                try {
                  const res = await apiClient.posts.reply(post.id, value(f, "reply"));
                  setComments((prev) => [...(prev ?? []), res.comment]);
                  onReplyAdded();
                  return true;
                } catch (e) {
                  onError(resolveErrorCode(e));
                  return false;
                } finally {
                  setBusy(false);
                }
              }}
            >
              <Field
                name="reply"
                type="textarea"
                label={tr("Your reply")}
                required
              />
            </PublishForm>
          )}
        </>
      )}
    </div>
  );
}

export function CirclePostCard({
  post,
  postCircle,
  tone,
  myProfileId,
  isGuest,
  showCircleBadge = false,
  repliesOpen,
  allowReport = false,
  onToggleReplies,
  onPostUpdated,
  onPostDeleted,
  onReported,
  onError,
}: {
  post: ForumPostItem;
  postCircle: CircleItem | null;
  tone: CircleTone;
  myProfileId: string | null;
  isGuest: boolean;
  showCircleBadge?: boolean;
  repliesOpen: boolean;
  allowReport?: boolean;
  onToggleReplies: () => void;
  onPostUpdated: (updater: (prev: ForumPostItem) => ForumPostItem) => void;
  onPostDeleted?: () => void;
  onReported?: () => void;
  onError: (msg: string) => void;
}) {
  const tr = useUiTranslation();
  const [busy, setBusy] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [reportReason, setReportReason] = useState<(typeof REPORT_REASONS)[number]>("harassment");
  const isMemberOfPostCircle = Boolean(postCircle?.is_member);

  return (
    <article className="card circle-post">
      <div className="post-header">
        <FlowerAvatar tone={tone} />
        <div className="post-header-meta">
          <div className="post-author-row">
            <Link
              href={route("member", post.author.profile_id)}
              className="circle-author-link"
            >
              {post.author.profile_id === myProfileId
                ? tr("You")
                : `@${post.author.pseudonym_handle}`}
            </Link>
            {post.author.verified_professional_specialty && (
              <span className="circle-pro-badge">
                {tr("Verified professional")} ·{" "}
                {tr.label(post.author.verified_professional_specialty)}
              </span>
            )}
            {showCircleBadge && postCircle && (
              <Link
                href={route("circle", postCircle.id)}
                className={`circle-topic-pill ${tone}`}
              >
                {postCircle.name.text}
              </Link>
            )}
          </div>
          <time dateTime={post.created_at}>
            {new Date(post.created_at).toLocaleString(tr.locale, {
              month: "short",
              day: "numeric",
              hour: "numeric",
              minute: "2-digit",
            })}
          </time>
        </div>
      </div>
      <h3>{post.title}</h3>
      <p className="post-body">{post.body}</p>
      <div className="post-actions">
        <button
          type="button"
          className={`post-action ${post.liked_by_me ? "is-liked" : ""}`}
          aria-pressed={post.liked_by_me}
          disabled={busy || isGuest || !isMemberOfPostCircle}
          title={
            !isMemberOfPostCircle && !isGuest
              ? tr("Join this circle to support posts")
              : undefined
          }
          onClick={async () => {
            setBusy(true);
            try {
              const res = await apiClient.posts.toggleLike(post.id);
              onPostUpdated((item) => ({
                ...item,
                liked_by_me: res.liked,
                like_count: res.like_count,
              }));
            } catch (e) {
              onError(resolveErrorCode(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          <Icon name="heart" width="18" height="18" />
          <span>{post.like_count}</span>
          <span className="post-action-label">
            {post.liked_by_me ? tr("Supported") : tr("Support")}
          </span>
        </button>
        <button
          type="button"
          className={`post-action circle-replies-button ${repliesOpen ? "is-open" : ""}`}
          aria-expanded={repliesOpen}
          aria-controls={`circle-replies-${post.id}`}
          onClick={onToggleReplies}
        >
          <Icon name="chat" width="18" height="18" />
          <span>
            {tr("Replies")} ({post.comment_count})
          </span>
        </button>
        <button
          type="button"
          className={`post-action ${post.saved_by_me ? "is-saved" : ""}`}
          aria-pressed={Boolean(post.saved_by_me)}
          disabled={busy || isGuest}
          onClick={async () => {
            setBusy(true);
            try {
              const res = await apiClient.posts.toggleSave(post.id);
              onPostUpdated((item) => ({ ...item, saved_by_me: res.saved }));
            } catch (e) {
              onError(resolveErrorCode(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          <Icon name="bookmark" width="18" height="18" />
          <span className="post-action-label">
            {post.saved_by_me ? tr("Saved") : tr("Save")}
          </span>
        </button>
        <div className="post-actions-end">
          {showCircleBadge && postCircle && (
            <Link
              href={route("circle", postCircle.id)}
              className="post-action post-action-subtle"
            >
              <span>{tr("Open circle")}</span>
            </Link>
          )}
          {allowReport && !isGuest && (
            <button
              type="button"
              className="post-action post-action-subtle"
              disabled={busy}
              onClick={() => setReportOpen((v) => !v)}
            >
              <Icon name="flag" width="16" height="16" />
              <span>{tr("Report")}</span>
            </button>
          )}
          {post.author.profile_id === myProfileId && onPostDeleted && (
            <button
              type="button"
              className="post-action post-action-subtle post-action-danger"
              disabled={busy}
              onClick={async () => {
                if (!window.confirm(tr("Delete this post and its replies?"))) return;
                setBusy(true);
                try {
                  await apiClient.posts.deletePost(post.id);
                  onPostDeleted();
                } catch (e) {
                  onError(resolveErrorCode(e));
                } finally {
                  setBusy(false);
                }
              }}
            >
              <span>{tr("Delete")}</span>
            </button>
          )}
        </div>
      </div>
      {reportOpen && (
        <div className="feature-form circle-report-box">
          <label className="field">
            {tr("Reason for report")}
            <select
              className="input"
              value={reportReason}
              onChange={(e) =>
                setReportReason(e.target.value as (typeof REPORT_REASONS)[number])
              }
            >
              {REPORT_REASONS.map((r) => (
                <option key={r} value={r}>
                  {tr.label(r)}
                </option>
              ))}
            </select>
          </label>
          <Button
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await apiClient.posts.report(post.id, {
                  targetType: "post",
                  targetId: post.id,
                  reason: reportReason,
                });
                setReportOpen(false);
                onReported?.();
              } catch (e) {
                onError(resolveErrorCode(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            {tr("Submit report")}
          </Button>
        </div>
      )}
      <PostReplies
        post={post}
        open={repliesOpen}
        isMember={!isGuest && isMemberOfPostCircle}
        myProfileId={myProfileId}
        tone={tone}
        onReplyAdded={() =>
          onPostUpdated((item) => ({
            ...item,
            comment_count: item.comment_count + 1,
          }))
        }
        onReplyDeleted={() =>
          onPostUpdated((item) => ({
            ...item,
            comment_count: Math.max(0, item.comment_count - 1),
          }))
        }
        onError={onError}
      />
    </article>
  );
}

export function ConnectedCommunity({
  page,
  id,
}: {
  page: string;
  id?: string;
}) {
  const tr = useUiTranslation();
  const language = useLanguage();
  const { user } = useAuth();
  const { t } = useFeatures();
  const router = useRouter();
  const [circles, setCircles] = useState<CircleItem[] | null>(null);
  const [posts, setPosts] = useState<ForumPostItem[]>([]);
  const [postsOffset, setPostsOffset] = useState(0);
  const [hasMorePosts, setHasMorePosts] = useState(false);
  const [search, setSearch] = useState("");
  const [filterCircleId, setFilterCircleId] = useState<string>("all");
  const [filterSaved, setFilterSaved] = useState(false);
  const [sortBy, setSortBy] = useState<"newest" | "top" | "mine">("newest");
  const [openRepliesIds, setOpenRepliesIds] = useState<Record<string, boolean>>({});
  const [reportNotice, setReportNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const selectedCircle =
    circles && id !== undefined
      ? circles.find((c, idx) => c.id === id || c.slug === id || String(idx) === id) ?? null
      : null;

  const refreshCirclesAndPosts = useCallback(async () => {
    try {
      if (page === "posts") {
        const res = await apiClient.posts.list({
          limit: 25,
          offset: postsOffset,
          ...(filterCircleId !== "all" ? { circleId: filterCircleId } : {}),
          ...(filterSaved ? { savedOnly: true } : {}),
        });
        setCircles(res.circles);
        setPosts(res.posts);
        setHasMorePosts(res.posts.length === 25);
        setError(null);
        return;
      }
      const { circles: loaded } = await apiClient.circles.list(language);
      setCircles(loaded);
      setError(null);
      if (page === "circle" && id !== undefined) {
        const matched =
          loaded.find((c, idx) => c.id === id || c.slug === id || String(idx) === id) ?? null;
        if (matched) {
          const { posts: fetched } = await apiClient.circles.posts(matched.id, {
            limit: 25,
            offset: postsOffset,
          });
          setPosts(fetched);
          setHasMorePosts(fetched.length === 25);
        }
      }
    } catch (e) {
      setError(resolveErrorCode(e));
    }
  }, [language, page, id, postsOffset, filterCircleId, filterSaved]);

  useEffect(() => {
    if (page === "member") return;
    let cancelled = false;
    queueMicrotask(() => {
      if (!cancelled) void refreshCirclesAndPosts();
    });
    return () => {
      cancelled = true;
    };
  }, [page, refreshCirclesAndPosts, user?.id]);

  if (page === "member") return <MemberProfileView id={id} />;

  const feedback = <ConnectionState error={error} refresh={refreshCirclesAndPosts} />;
  if (circles === null) {
    return (
      <>
        {feedback}
        {!error && <Skeleton label={tr("Loading your space…")} />}
      </>
    );
  }

  if ((page === "circle" || page === "new-post") && !selectedCircle) {
    return (
      <Empty>
        {tr("This page isn’t available.")}
        <Go page="circles">{tr("Back to circles")}</Go>
      </Empty>
    );
  }

  if (page === "new-circle") {
    return (
      <>
        {feedback}
        <Go page="circles">{tr("Back to circles")}</Go>
        <Title
          title={tr("Create a circle")}
          description={tr("Start a supportive space around a shared topic.")}
        />
        {user?.isGuest ? (
          <Card>
            <p>{tr("Please sign in with a registered account to create a circle.")}</p>
            <Go page="space" variant="primary">
              {tr("Sign in to create a circle")}
            </Go>
          </Card>
        ) : (
          <Card>
            <PublishForm
              busy={busy}
              label={tr("Create circle")}
              consent="This circle name and description will be visible to community members."
              submit={async (f) => {
                setBusy(true);
                setError(null);
                try {
                  const policyRaw = value(f, "membershipPolicy");
                  const membershipPolicy =
                    policyRaw === "approval" ? "approval" : "open";
                  const res = await apiClient.circles.create({
                    name: value(f, "name"),
                    description: value(f, "description"),
                    membershipPolicy,
                  });
                  router.push(route("circle", res.circle.id));
                  return true;
                } catch (e) {
                  setError(resolveErrorCode(e));
                  return false;
                } finally {
                  setBusy(false);
                }
              }}
            >
              <Field
                name="name"
                label={tr("Circle name")}
                maxLength={120}
                required
              />
              <Field
                name="description"
                label={tr("What is this circle for?")}
                type="textarea"
                maxLength={500}
              />
              <label className="field">
                {tr("Who can join?")}
                <select className="input" name="membershipPolicy" defaultValue="open">
                  <option value="open">{tr("Open — anyone signed in can join")}</option>
                  <option value="approval">{tr("Approval required")}</option>
                </select>
              </label>
            </PublishForm>
          </Card>
        )}
      </>
    );
  }

  if (page === "new-post" && selectedCircle) {
    return (
      <>
        {feedback}
        <Go page="circle" id={selectedCircle.id}>
          {tr("Back to circle")}
        </Go>
        <Title
          title={tr("Start a conversation")}
          description={selectedCircle.name.text}
        />
        {!selectedCircle.is_member ? (
          <Button
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await apiClient.circles.join(selectedCircle.id);
                await refreshCirclesAndPosts();
              } catch (e) {
                setError(resolveErrorCode(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            {tr("Join circle")}
          </Button>
        ) : (
          <Card>
            <PublishForm
              busy={busy}
              label={tr("Publish post")}
              consent="My display name and this post will be visible to signed-in members."
              submit={async (f) => {
                setBusy(true);
                setError(null);
                try {
                  await apiClient.circles.createPost(
                    selectedCircle.id,
                    value(f, "title"),
                    value(f, "body"),
                  );
                  router.push(route("circle", selectedCircle.id));
                  return true;
                } catch (e) {
                  setError(resolveErrorCode(e));
                  return false;
                } finally {
                  setBusy(false);
                }
              }}
            >
              <Field
                name="title"
                label={tr("Your question or title")}
                maxLength={200}
                required
              />
              <Field
                name="body"
                label={tr("What would you like to share?")}
                type="textarea"
                maxLength={10000}
                required
              />
            </PublishForm>
          </Card>
        )}
      </>
    );
  }

  const myProfileId = user?.publicProfileId ?? null;
  const circleIndexById = new Map(circles.map((c, idx) => [c.id, idx]));
  const circleById = new Map(circles.map((c) => [c.id, c]));
  const selectedCircleIdx = selectedCircle
    ? Math.max(0, circles.findIndex((c) => c.id === selectedCircle.id))
    : 0;
  const selectedTone: CircleTone = CIRCLE_TONES[selectedCircleIdx % CIRCLE_TONES.length];

  const sortedPosts = [...posts]
    .filter((p) => (sortBy === "mine" ? p.author.profile_id === myProfileId : true))
    .sort((a, b) =>
      sortBy === "top"
        ? b.like_count - a.like_count
        : new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    );

  function renderCirclePostCard(
    post: ForumPostItem,
    postIdx: number,
    postCircle: CircleItem | null,
    showCircleBadge: boolean,
  ) {
    const baseIdx = postCircle ? (circleIndexById.get(postCircle.id) ?? 0) : selectedCircleIdx;
    const postTone = CIRCLE_TONES[(baseIdx + postIdx) % CIRCLE_TONES.length];
    return (
      <CirclePostCard
        key={post.id}
        post={post}
        postCircle={postCircle}
        tone={postTone}
        myProfileId={myProfileId}
        isGuest={Boolean(user?.isGuest)}
        showCircleBadge={showCircleBadge}
        repliesOpen={Boolean(openRepliesIds[post.id])}
        allowReport
        onToggleReplies={() =>
          setOpenRepliesIds((prev) => ({
            ...prev,
            [post.id]: !prev[post.id],
          }))
        }
        onPostUpdated={(updater) =>
          setPosts((prev) => {
            const next = prev.map((item) => (item.id === post.id ? updater(item) : item));
            return page === "posts" && filterSaved
              ? next.filter((item) => Boolean(item.saved_by_me))
              : next;
          })
        }
        onPostDeleted={() =>
          setPosts((prev) => prev.filter((item) => item.id !== post.id))
        }
        onReported={() => setReportNotice("Report submitted for human moderation review.")}
        onError={(msg) => setError(msg)}
      />
    );
  }

  return (
    <>
      {feedback}
      {reportNotice && <Notice>{tr(reportNotice)}</Notice>}
      {page === "posts" ? (
        <div className="circles-room">
          <Title
            title={tr("Around the community")}
            description={tr("Recent conversations across all open circles.")}
          >
            <div className="action-row">
              {!user?.isGuest && (
                <Go page="new-circle" variant="primary">
                  {tr("＋ Create circle")}
                </Go>
              )}
              <Go page="circles">{tr("Browse circles")}</Go>
              <Go page="gatherings">{tr("Community gatherings")}</Go>
            </div>
          </Title>
          <div className="circle-feed-heading">
            <div className="circle-sort" role="group" aria-label={tr("Filter by circle")}>
              <button
                type="button"
                className={`circle-sort-chip ${filterCircleId === "all" ? "active" : ""}`}
                aria-pressed={filterCircleId === "all"}
                onClick={() => {
                  setFilterCircleId("all");
                  setPostsOffset(0);
                }}
              >
                {tr("All circles")}
              </button>
              {circles.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  className={`circle-sort-chip ${filterCircleId === c.id ? "active" : ""}`}
                  aria-pressed={filterCircleId === c.id}
                  onClick={() => {
                    setFilterCircleId(c.id);
                    setPostsOffset(0);
                  }}
                >
                  {c.name.text}
                </button>
              ))}
            </div>
            <div className="circle-sort" role="group" aria-label={tr("Filter and sort conversations")}>
              {!user?.isGuest && (
                <button
                  type="button"
                  className={`circle-sort-chip ${filterSaved ? "active" : ""}`}
                  aria-pressed={filterSaved}
                  onClick={() => {
                    setFilterSaved((v) => !v);
                    setPostsOffset(0);
                  }}
                >
                  <Icon name="bookmark" width="14" height="14" />
                  <span>{tr("Saved posts")}</span>
                </button>
              )}
              {posts.length > 0 &&
                (
                  [
                    ["newest", "Newest"],
                    ["top", "Most supported"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    className={`circle-sort-chip ${sortBy === key ? "active" : ""}`}
                    aria-pressed={sortBy === key}
                    onClick={() => setSortBy(key)}
                  >
                    {tr(label)}
                  </button>
                ))}
            </div>
          </div>
          {!sortedPosts.length ? (
            <div className="circle-starter">
              <FlowerAvatar tone="pink" />
              <h3>
                {filterSaved ? tr("No saved posts yet.") : tr("No conversations yet.")}
              </h3>
              <p>
                {filterSaved
                  ? tr("Tap Save on any post to revisit it here anytime.")
                  : tr("No conversations yet. Start one when you feel ready.")}
              </p>
            </div>
          ) : (
            <div className="circle-thread-list">
              {sortedPosts.map((post, idx) =>
                renderCirclePostCard(post, idx, circleById.get(post.circle_id) ?? null, true),
              )}
            </div>
          )}
          <div className="action-row">
            {postsOffset > 0 && (
              <Button
                variant="secondary"
                onClick={() => setPostsOffset((o) => Math.max(0, o - 25))}
              >
                {tr("Latest posts")}
              </Button>
            )}
            {hasMorePosts && (
              <Button
                variant="secondary"
                onClick={() => setPostsOffset((o) => o + 25)}
              >
                {tr("Older posts")}
              </Button>
            )}
          </div>
        </div>
      ) : !selectedCircle ? (
        <>
          <Title
            title={t("community")}
            description={tr("Small conversations. Shared experiences. A place to feel heard.")}
          >
            <div className="action-row">
              {!user?.isGuest ? (
                <Go page="new-circle" variant="primary">
                  {tr("＋ Create circle")}
                </Go>
              ) : (
                <Go page="space" variant="primary">
                  {tr("Sign in to create a circle")}
                </Go>
              )}
              <Go page="posts">{tr("All conversations")}</Go>
              <Go page="gatherings">{tr("Community gatherings")}</Go>
              {!user?.isGuest && <Go page="messages">{tr("Private conversations")}</Go>}
            </div>
          </Title>
          <label className="field">
            {tr("Find a circle")}
            <input
              className="input"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={tr("Health, relationships, everyday life…")}
            />
          </label>
          <div className="circle-grid">
            {circles
              .filter((c) =>
                `${c.name.text} ${c.description.text}`
                  .toLowerCase()
                  .includes(search.toLowerCase()),
              )
              .map((c, idx) => (
                <Card
                  interactive
                  key={c.id}
                  className={`circle-card circle-color-${idx % 3}`}
                >
                  <span className="circle-symbol" aria-hidden="true">
                    {["✳", "☀", "♡", "◒", "♧", "✧"][idx % 6]}
                  </span>
                  <h2>{c.name.text}</h2>
                  <p>
                    {c.description.text ||
                      tr("Questions and conversations, together in one space.")}
                  </p>
                  <Go overlay page="circle" id={c.id}>
                    {tr("Open circle")}
                    {c.is_member ? tr(" · Joined") : ""}
                  </Go>
                </Card>
              ))}
          </div>
        </>
      ) : (
        <div className="circles-room">
          <div className="circle-room-top">
            <Link href={route("circles")} className="feature-link circle-back-link">
              <Icon name="back" width="16" height="16" />
              {tr("Back to circles")}
            </Link>
            <div className="action-row">
              <Go page="gatherings">{tr("Community gatherings")}</Go>
              {!user?.isGuest && <Go page="messages">{tr("Private conversations")}</Go>}
            </div>
          </div>
          <header className={`card circle-banner ${selectedTone}`}>
            <div className="circle-room-title">
              <FlowerAvatar tone={selectedTone} />
              <div>
                <span className="eyebrow">{t("community")}</span>
                <div className="feature-title-row">
                  <h1>{selectedCircle.name.text}</h1>
                  <PageGuideButton key="circle" page="circle" />
                </div>
              </div>
            </div>
            <p>
              {selectedCircle.description.text ||
                tr("Small conversations. Shared experiences. A place to feel heard.")}
            </p>
            <div className="circle-room-actions">
              {user?.isGuest ? (
                <Go page="space" variant="primary">
                  {tr("Sign in to join circles and post")}
                </Go>
              ) : (
                <>
                  <Button
                    variant={selectedCircle.is_member ? "secondary" : "primary"}
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true);
                      setError(null);
                      try {
                        if (selectedCircle.is_member) {
                          await apiClient.circles.leave(selectedCircle.id);
                        } else {
                          await apiClient.circles.join(selectedCircle.id);
                        }
                        await refreshCirclesAndPosts();
                      } catch (e) {
                        setError(resolveErrorCode(e));
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {selectedCircle.is_member ? tr("Leave circle") : tr("Join circle")}
                  </Button>
                  {selectedCircle.is_member && (
                    <Button
                      variant="quiet"
                      disabled={busy}
                      onClick={async () => {
                        const currentlyEnabled = selectedCircle.notifications_enabled ?? true;
                        setBusy(true);
                        setError(null);
                        try {
                          await apiClient.circles.notifications(
                            selectedCircle.id,
                            !currentlyEnabled,
                            currentlyEnabled ? "muted" : "instant",
                          );
                          await refreshCirclesAndPosts();
                        } catch (e) {
                          setError(resolveErrorCode(e));
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      {(selectedCircle.notifications_enabled ?? true)
                        ? tr("Mute circle")
                        : tr("Unmute circle")}
                    </Button>
                  )}
                </>
              )}
              <span className="circle-pseudonym-hint">
                <Icon name="lock" width="14" height="14" />
                {tr("Pseudonymous names protect your identity.")}
              </span>
            </div>
          </header>

          <div className="circle-content">
            <section className="circle-thread-main">
              {!user?.isGuest && selectedCircle.is_member && (
                <Link
                  href={route("new-post", selectedCircle.id)}
                  className="circle-write-button"
                >
                  <FlowerAvatar tone={selectedTone} />
                  <span>{tr("Start a conversation")}</span>
                  <Icon name="plus" width="20" height="20" />
                </Link>
              )}
              <div className="circle-feed-heading">
                <h2>{tr("Conversations")}</h2>
                {posts.length > 0 && (
                  <div className="circle-sort" role="group" aria-label={tr("Sort conversations")}>
                    {(
                      [
                        ["newest", "Newest"],
                        ["top", "Most supported"],
                        ...(myProfileId ? ([["mine", "My posts"]] as const) : []),
                      ] as const
                    ).map(([key, label]) => (
                      <button
                        key={key}
                        type="button"
                        className={`circle-sort-chip ${sortBy === key ? "active" : ""}`}
                        aria-pressed={sortBy === key}
                        onClick={() => setSortBy(key)}
                      >
                        {tr(label)}
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {!sortedPosts.length && (
                <div className="circle-starter">
                  <FlowerAvatar tone={selectedTone} />
                  <h3>
                    {sortBy === "mine"
                      ? tr("You haven’t posted in this circle yet.")
                      : tr("No conversations yet.")}
                  </h3>
                  <p>
                    {sortBy === "mine"
                      ? tr("Share a thought or question whenever you feel ready.")
                      : tr("No conversations yet. Start one when you feel ready.")}
                  </p>
                </div>
              )}
              <div className="circle-thread-list">
                {sortedPosts.map((post, postIdx) =>
                  renderCirclePostCard(post, postIdx, selectedCircle, false),
                )}
              </div>
              <div className="action-row">
                {postsOffset > 0 && (
                  <Button
                    variant="secondary"
                    onClick={() => setPostsOffset((o) => Math.max(0, o - 25))}
                  >
                    {tr("Latest posts")}
                  </Button>
                )}
                {hasMorePosts && (
                  <Button
                    variant="secondary"
                    onClick={() => setPostsOffset((o) => o + 25)}
                  >
                    {tr("Older posts")}
                  </Button>
                )}
              </div>
            </section>
            <aside className="card circle-rules">
              <span className="circle-rules-badge" aria-hidden="true">
                <Icon name="leaf" width="20" height="20" />
              </span>
              <h2>{tr("Kind & safe space")}</h2>
              <p>
                {tr(
                  "Posts are shared with signed-in members. Use a display name you feel comfortable sharing.",
                )}
              </p>
              <Go page="guidelines" variant="secondary">
                {tr("Guidelines & help")}
              </Go>
              <Go page="consultation" variant="secondary">
                {tr("Consultation")}
              </Go>
            </aside>
          </div>
        </div>
      )}
    </>
  );
}

export function ConnectedMessages({ id }: { id?: string }) {
  const tr = useUiTranslation();
  const { user } = useAuth();
  const userId = user?.id;
  const isGuest = user?.isGuest;
  const router = useRouter();
  const [conversations, setConversations] = useState<ConversationItem[] | null>(null);
  const [messages, setMessages] = useState<PrivateMessageItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pollingRef = useRef(false);

  const refresh = useCallback(async () => {
    if (!userId || isGuest || pollingRef.current) return;
    pollingRef.current = true;
    try {
      const res = await apiClient.messages.list(id);
      setConversations(res.conversations);
      setMessages(res.messages);
      setError(null);
    } catch (e) {
      setError(resolveErrorCode(e));
    } finally {
      pollingRef.current = false;
    }
  }, [id, userId, isGuest]);

  useEffect(() => {
    const t0 = setTimeout(() => void refresh(), 0);
    const timer = setInterval(() => {
      if (!document.hidden) void refresh();
    }, 5000);
    const onVis = () => {
      if (!document.hidden) void refresh();
    };
    document.addEventListener("visibilitychange", onVis);
    return () => {
      clearTimeout(t0);
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [refresh]);

  const feedback = <ConnectionState error={error} refresh={refresh} />;
  if (conversations === null) {
    return (
      <>
        {feedback}
        {!error && <Skeleton label={tr("Loading your space…")} />}
      </>
    );
  }

  const thread = id ? conversations.find((c) => c.id === id) : undefined;
  if (id && !thread) {
    return (
      <>
        {feedback}
        <Empty>
          {tr("This conversation is unavailable.")}
          <Go page="messages">{tr("Private conversations")}</Go>
        </Empty>
      </>
    );
  }

  const myProfileId = user?.publicProfileId ?? null;
  const peerLabel = (peer: ConversationItem["peer"]) =>
    peer.display_name ? peer.display_name : `@${peer.pseudonym_handle}`;
  const threadDisplayName = thread
    ? thread.organization_name || peerLabel(thread.peer)
    : "";
  const threadProfileHref = thread
    ? thread.organization_id
      ? route("report", thread.organization_id)
      : thread.peer.verified_professional_specialty
        ? route("consultation", thread.peer.profile_id)
        : null
    : null;
  const threadDescription = thread
    ? thread.organization_id
      ? `${tr.label(thread.organization_type || "organization")} · ${tr("Verified organization")}`
      : thread.peer.verified_professional_specialty
        ? `${tr.label(thread.peer.verified_professional_specialty)} · ${tr("Verified professional")}`
        : tr("Only accepted participants can read and send messages.")
    : tr("Only accepted participants can read and send messages.");

  return (
    <>
      {feedback}
      {thread ? (
        <header className="feature-title chat-header">
          <div className="chat-header-identity">
            {thread.peer.photo_url && (
              <Image
                src={thread.peer.photo_url}
                alt={threadDisplayName}
                width={52}
                height={52}
                unoptimized
                className="chat-header-avatar"
              />
            )}
            <div>
              <h1>
                {threadProfileHref ? (
                  <Link
                    href={threadProfileHref}
                    className="chat-peer-name-link"
                    title={tr("View profile")}
                  >
                    {threadDisplayName}
                  </Link>
                ) : (
                  threadDisplayName
                )}
              </h1>
              <p>{threadDescription}</p>
            </div>
          </div>
          <ButtonLink variant="secondary" href={route("messages")}>
            {tr("All conversations")}
          </ButtonLink>
        </header>
      ) : (
        <Title
          title={tr("Private conversations")}
          description={tr("Only accepted participants can read and send messages.")}
        />
      )}
      {!thread ? (
        <>
          <div className="action-row">
            <Go page="circles">{tr("Find your circle")}</Go>
            <Go page="consultation">{tr("Consultation specialists")}</Go>
            <Go page="report">{tr("Request support")}</Go>
          </div>
          <Notice>
            {tr("Tap a member’s name in a circle or choose a consultation specialist to start talking.")}
          </Notice>
          {!conversations.length && (
            <Empty>{tr("No conversations yet. Start one when you feel ready.")}</Empty>
          )}
          {conversations.map((item) => {
            const itemTitle = item.organization_name || peerLabel(item.peer);
            const itemSub = item.organization_id
              ? tr.label(item.organization_type || "organization")
              : item.peer.verified_professional_specialty
                ? tr.label(item.peer.verified_professional_specialty)
                : "";
            return (
              <Card interactive key={item.id} className="consult-history-card">
                <div className="consult-card-top">
                  {item.peer.photo_url && (
                    <Image
                      src={item.peer.photo_url}
                      alt={itemTitle}
                      width={60}
                      height={60}
                      unoptimized
                      className="consult-avatar"
                    />
                  )}
                  <div>
                    <h2>
                      {itemTitle}
                      {itemSub ? ` · ${itemSub}` : ""}
                    </h2>
                    <p className="status-pill">
                      {item.status === "pending_request"
                        ? !item.is_initiator
                          ? tr("Incoming request")
                          : tr("Request sent")
                        : tr.label(item.status)}
                    </p>
                  </div>
                </div>
                <Go overlay page="conversation" id={item.id}>
                  {tr("Open conversation")}
                </Go>
              </Card>
            );
          })}
        </>
      ) : (
        <>
          {thread.status === "pending_request" ? (
            <Card>
              <p>
                {!thread.is_initiator
                  ? tr("This person would like to talk with you.")
                  : tr("Wait for the other person to accept your request.")}
              </p>
              {!thread.is_initiator && (
                <div className="action-row">
                  <Button
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true);
                      try {
                        await apiClient.messages.decide(thread.id, true);
                        await refresh();
                      } catch (e) {
                        setError(resolveErrorCode(e));
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {tr("Accept request")}
                  </Button>
                  <Button
                    disabled={busy}
                    variant="secondary"
                    onClick={async () => {
                      setBusy(true);
                      try {
                        await apiClient.messages.decide(thread.id, false);
                        await refresh();
                      } catch (e) {
                        setError(resolveErrorCode(e));
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    {tr("Decline")}
                  </Button>
                </div>
              )}
            </Card>
          ) : thread.status === "declined" ? (
            <Empty>{tr("This request was declined.")}</Empty>
          ) : thread.status === "blocked" ? (
            <Empty>{tr("This conversation is blocked.")}</Empty>
          ) : (
            <>
              <div className="chat-thread-shell">
                <p className="chat-encryption-note">
                  {tr(
                    "Messages are encrypted at rest on the server and refresh every 5 seconds while this page is open.",
                  )}
                </p>
                <div
                  className="connected-messages"
                  role="log"
                  aria-label={tr("Messages")}
                >
                  {!messages.length && (
                    <Empty>{tr("Say hello when you feel ready.")}</Empty>
                  )}
                  {messages.map((message) => {
                    const isMine = message.sender_profile_id === myProfileId;
                    const timeLabel = new Date(message.created_at).toLocaleTimeString(tr.locale, {
                      hour: "numeric",
                      minute: "2-digit",
                    });
                    return (
                      <div
                        className={`chat-message-row ${isMine ? "mine" : "theirs"}`}
                        key={message.id}
                      >
                        <article className={`connected-message ${isMine ? "mine" : "theirs"}`}>
                          <p className="preserve-lines">{message.body}</p>
                        </article>
                        <div className="chat-message-meta">
                          <time dateTime={message.created_at}>{timeLabel}</time>
                          {!message.is_deleted && isMine && (
                            <button
                              type="button"
                              className="chat-delete-btn"
                              disabled={busy}
                              onClick={async () => {
                                setBusy(true);
                                try {
                                  await apiClient.messages.deleteMessage(
                                    thread.id,
                                    message.id,
                                  );
                                  await refresh();
                                } catch (e) {
                                  setError(resolveErrorCode(e));
                                } finally {
                                  setBusy(false);
                                }
                              }}
                            >
                              {tr("Delete")}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
              <Card className="chat-composer-card">
                <form
                  className="chat-composer-form"
                  onSubmit={async (event) => {
                    event.preventDefault();
                    const form = event.currentTarget;
                    const fd = new FormData(form);
                    const msgText = value(fd, "message");
                    if (!msgText) return;
                    setBusy(true);
                    setError(null);
                    try {
                      await apiClient.messages.send(thread.id, msgText);
                      form.reset();
                      await refresh();
                    } catch (e) {
                      setError(resolveErrorCode(e));
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  <fieldset disabled={busy}>
                    <textarea
                      className="input"
                      name="message"
                      rows={2}
                      required
                      maxLength={4000}
                      aria-label={tr("Your message")}
                      placeholder={tr("Write a private message…")}
                    />
                    <div className="chat-composer-bar">
                      <label className="check-label">
                        <input type="checkbox" required />
                        <span>{tr("Store and send this message to this person.")}</span>
                      </label>
                      <Button type="submit" loading={busy}>
                        {tr("Send message")}
                      </Button>
                    </div>
                  </fieldset>
                </form>
              </Card>
            </>
          )}
          <div className="chat-footer-actions">
            <Button
              variant="quiet"
              disabled={busy}
              onClick={async () => {
                if (!window.confirm(tr("Leave and hide this conversation from your list?"))) {
                  return;
                }
                setBusy(true);
                try {
                  await apiClient.messages.leave(thread.id);
                  router.replace(route("messages"));
                } catch (e) {
                  setError(resolveErrorCode(e));
                } finally {
                  setBusy(false);
                }
              }}
            >
              {tr("Leave conversation")}
            </Button>
            {!thread.organization_id && (
              <Button
                variant="quiet"
                disabled={busy}
                onClick={async () => {
                  if (
                    !window.confirm(
                      tr("Block this person and stop location sharing with them?"),
                    )
                  ) {
                    return;
                  }
                  setBusy(true);
                  try {
                    await apiClient.profiles.block(thread.peer.profile_id);
                    router.replace(route("messages"));
                  } catch (e) {
                    setError(resolveErrorCode(e));
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                {tr("Block person")}
              </Button>
            )}
          </div>
        </>
      )}
    </>
  );
}
