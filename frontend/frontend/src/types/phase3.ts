import type { LocalizedField } from "./phase2";

export interface AuthorPublicBadge {
  profile_id: string;
  pseudonym_handle: string;
  avatar_seed: string;
  verified_professional_specialty: string | null;
  display_name?: string | null;
  photo_url?: string | null;
  public_contact?: string | null;
  location_text?: string | null;
}

export interface CircleItem {
  id: string;
  slug: string;
  name: LocalizedField;
  description: LocalizedField;
  membership_policy: string;
  is_public_readable: boolean;
  has_assigned_moderator: boolean;
  is_member: boolean;
  notifications_enabled: boolean | null;
  digest_mode: string | null;
}

export interface ForumPostItem {
  id: string;
  circle_id: string;
  author: AuthorPublicBadge;
  title: string;
  body: string;
  visibility_status: string;
  like_count: number;
  liked_by_me: boolean;
  saved_by_me?: boolean;
  comment_count: number;
  created_at: string;
  updated_at: string;
}

export interface ForumCommentItem {
  id: string;
  post_id: string;
  parent_comment_id: string | null;
  author: AuthorPublicBadge;
  body: string;
  visibility_status: string;
  created_at: string;
}

export interface PublicProfileView {
  id: string;
  pseudonym_handle: string;
  avatar_seed: string;
  bio: string | null;
  verified_professional_specialty: string | null;
}

export interface ConversationItem {
  id: string;
  conversation_type: string;
  status: string;
  is_initiator: boolean;
  peer: AuthorPublicBadge;
  organization_id?: string | null;
  organization_name?: string | null;
  organization_type?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PrivateMessageItem {
  id: string;
  conversation_id: string;
  sender_profile_id: string;
  body: string;
  created_at: string;
  is_deleted: boolean;
}

export interface GroupSessionSummary {
  id: string;
  host_professional_id: string;
  host_pseudonym: string;
  organization_id: string | null;
  title: LocalizedField;
  description: LocalizedField;
  scheduled_at: string;
  duration_mins: number;
  eligibility_policy: string;
  max_participants: number;
  status: string;
  my_participation_status: string | null;
}

export interface GroupSessionDetail extends GroupSessionSummary {
  meeting_url: string | null;
}
