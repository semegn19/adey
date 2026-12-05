export interface AlertDeliveryItem {
  id: string;
  recipient_type: string;
  recipient_ref: string;
  channel: string;
  is_simulated: boolean;
  delivery_status: string;
  status_detail: string;
  distance_band: string | null;
  last_distance_meters: number | null;
  attempted_at: string;
  acknowledged_at: string | null;
}

export interface SafetyEventItem {
  id: string;
  event_type: "sos" | "duress" | string;
  trigger_method: "button" | "voice" | "shake" | string;
  status: string;
  location_session_id: string | null;
  has_audio: boolean;
  audio_filename: string | null;
  honest_status_notice: string;
  platform_limitation_notice: string;
  created_at: string;
  cancelled_at: string | null;
  resolved_at: string | null;
  deliveries: AlertDeliveryItem[];
}

export interface IncomingTrustedAlertItem {
  delivery_id: string;
  safety_event_id: string;
  event_type: string;
  event_status: string;
  delivery_status: string;
  sender_handle: string;
  location_session_id: string | null;
  attempted_at: string;
  acknowledged_at: string | null;
}

export interface NearbyPresenceItem {
  is_available: boolean;
  lat_coarse: number | null;
  lng_coarse: number | null;
  radius_meters: number | null;
  expires_at: string | null;
  eligibility_notice: string;
  safety_expectation_notice: string;
}

export interface NearbyAlertItem {
  delivery_id: string;
  safety_event_id: string;
  event_status: string;
  delivery_status: string;
  response_action: string | null;
  live_distance_agreed: boolean;
  current_distance_meters: number | null;
  distance_band: string;
  coarse_lat: number;
  coarse_lng: number;
  sender_handle: string | null;
  attempted_at: string;
  acknowledged_at: string | null;
  camouflaged_notice?: string;
  safety_expectation_notice: string;
  platform_limitation_notice: string;
}

export interface DiaryEntryItem {
  id: string;
  title: string;
  narrative: string;
  incident_occurred_at: string | null;
  location_text: string | null;
  category: string | null;
  person: string | null;
  relationship: string | null;
  witnesses: string | null;
  impact: string | null;
  next_steps: string | null;
  tags: string[];
  content_sha256: string;
  has_audio: boolean;
  audio_filename: string | null;
  created_at: string;
  updated_at: string;
}

export interface DiaryExportPayload {
  disclaimer: string;
  exported_at: string;
  entry_count: number;
  entries: Array<DiaryEntryItem & { edit_history: Array<Record<string, unknown>> }>;
}

export interface TrustedContactItem {
  id: string;
  display_name: string;
  relationship_label: string | null;
  contact_channel: "in_app" | "sms" | string;
  status: "invited" | "confirmed" | "revoked" | string;
  confirmed_at: string | null;
  revoked_at: string | null;
  created_at: string;
  simulated_confirmation_code: string | null;
}

export interface LocationShareItem {
  id: string;
  owner_user_id: string;
  owner_pseudonym: string | null;
  purpose: "trusted_contact" | "walking_buddy" | "sos" | string;
  recipient_user_ids: string[];
  recipient_contact_ids: string[];
  status: string;
  expires_at: string;
  last_lat: number | null;
  last_lng: number | null;
  last_ping_at: string | null;
  is_stale: boolean;
  stopped_at: string | null;
  created_at: string;
}

export interface BuddyAuthorBadge {
  profile_id: string;
  pseudonym_handle: string;
  avatar_seed: string;
  verified_professional_specialty: string | null;
}

export interface WalkingBuddyRequestItem {
  id: string;
  author: BuddyAuthorBadge;
  origin_area: string;
  destination_area: string;
  departure_window_start: string;
  departure_window_end: string;
  details: string | null;
  status: string;
  safety_disclaimer: string;
  created_at: string;
}

export interface WalkingBuddyMatchItem {
  id: string;
  request_a_id: string;
  request_b_id: string;
  partner: BuddyAuthorBadge;
  is_initiator: boolean;
  my_consented: boolean;
  partner_consented: boolean;
  consent_a: boolean;
  consent_b: boolean;
  origin_area: string;
  destination_area: string;
  departure_window_start: string;
  departure_window_end: string;
  details: string | null;
  my_location_session_id: string | null;
  partner_location_session_id: string | null;
  next_check_in_at: string | null;
  status: string;
  safety_disclaimer: string;
  created_at: string;
}
