import type {
  AuthResponse, CommentItem, CommunityContentReportItem, CommunityPost, NotificationItem, CommunityPostAttachment, CommunityPostComment, CommunityPostImage, CommunityChatMessage, CreateReportPayload, GeographicState, HistoryItem,
  Community, GeographicWard, LocalGovernmentArea, PublicCommunityFeedPost, PublicCommunityPostDetail, RegisterPayload, Report, ReportAttachment, User,
} from "../types/api";

export const API_URL = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const TOKEN_KEY = "govconnectx_access_token";

type CommunityListing = { id: number; listing_type: "lost" | "found"; title: string; description: string; location_text: string; contact_instructions: string; created_at: string };
type ServiceDirectoryEntry = { id: number; name: string; category: string; description: string; address: string; phone: string | null; website: string | null; is_verified: boolean };
type AdminCommunityListing = CommunityListing & { moderation_status: string };
type Preferences = { email_notifications: boolean; in_app_notifications: boolean; sms_notifications: boolean; sms_consent_at: string | null; sms_consent_revoked_at: string | null; phone_number: string | null; phone_verified_at: string | null; preferred_language: "en" | "ha" | "yo" | "ig"; updated_at: string };
type Department = { id: number; name: string; description: string | null; is_active: boolean; created_at: string };
type DepartmentMember = { id: number; full_name: string; role: string };
type DepartmentPerformance = { department_id: number; scope: string; total_reports: number; open_reports: number; resolved_reports: number; overdue_reports: number; resolution_rate_percent: number; average_resolution_hours: number | null; status_counts: Record<string, number>; measurement_note: string };

type NotificationDeliverySummary = { by_status: Record<string, number>; by_channel: Record<string, number>; queued: number; sending: number; sent: number; failed: number };
type NotificationDeliveryItem = { id: number; channel: "email" | "sms"; destination: string; status: "queued" | "sending" | "sent" | "failed"; attempts: number; max_attempts: number; next_attempt_at: string | null; last_error: string | null; created_at: string | null; sent_at: string | null };
type NotificationDeliveryReport = { summary: NotificationDeliverySummary; items: NotificationDeliveryItem[] };

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API_URL}/api/v1${path}`, { ...options, headers });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch { /* Keep the status-based message. */ }
    if (response.status === 401) tokenStore.clear();
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

async function requestBlob(path: string): Promise<Blob> {
  const headers = new Headers();
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API_URL}/api/v1${path}`, { headers });
  if (!response.ok) {
    let message = `Download failed (${response.status})`;
    try { const body = await response.json(); message = body.detail ?? message; } catch { /* Keep fallback. */ }
    if (response.status === 401) tokenStore.clear();
    throw new Error(message);
  }
  return response.blob();
}

export const api = {
  states: () => request<GeographicState[]>("/locations/states"),
  lgas: (stateCode: string) => request<LocalGovernmentArea[]>(`/locations/states/${encodeURIComponent(stateCode)}/lgas`),
  wards: (lgaCode: string) => request<GeographicWard[]>(`/locations/lgas/${encodeURIComponent(lgaCode)}/wards`),
  communities: (wardCode: string) => request<Community[]>(`/locations/wards/${encodeURIComponent(wardCode)}/communities`),
  createWard: (payload: { code: string; name: string; lga_code: string }) => request<GeographicWard>("/locations/admin/wards", { method: "POST", body: JSON.stringify(payload) }),
  createCommunity: (payload: { code: string; name: string; ward_code: string }) => request<Community>("/locations/admin/communities", { method: "POST", body: JSON.stringify(payload) }),
  register: (p: RegisterPayload) => request<User>("/auth/register", { method: "POST", body: JSON.stringify(p) }),
  login: (email: string, password: string) => request<AuthResponse>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  me: () => request<User>("/auth/me"),
  requestPasswordReset: (email: string) => request<{ message: string }>("/auth/password-reset/request", { method: "POST", body: JSON.stringify({ email }) }),
  completePasswordReset: (token: string, new_password: string) => request<{ message: string }>("/auth/password-reset/complete", { method: "POST", body: JSON.stringify({ token, new_password }) }),
  securityActivity: () => request<{ id: number; event_type: string; ip_address: string | null; user_agent: string | null; created_at: string | null }[]>("/auth/security/activity"),
  revokeSessions: () => request<{ message: string }>("/auth/security/revoke-sessions", { method: "POST" }),
  reports: () => request<Report[]>("/reports"),
  report: (id: number) => request<Report>(`/reports/${id}`),
  createReport: (p: CreateReportPayload) => request<Report>("/reports", { method: "POST", body: JSON.stringify(p) }),
  reportHistory: (id: number) => request<HistoryItem[]>(`/reports/${id}/history`),
  reportComments: (id: number) => request<CommentItem[]>(`/reports/${id}/comments`),
  addReportComment: (id: number, body: string, isInternal = false) => request<CommentItem>(`/reports/${id}/comments`, { method: "POST", body: JSON.stringify({ body, is_internal: isInternal }) }),
  reportAttachments: (id: number) => request<ReportAttachment[]>(`/reports/${id}/attachments`),
  uploadReportAttachment: (id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ReportAttachment>(`/reports/${id}/attachments`, { method: "POST", body: form });
  },
  downloadReportAttachment: (reportId: number, attachmentId: number) => requestBlob(`/reports/${reportId}/attachments/${attachmentId}/download`),

  duplicateHint: (id: number) => request<{ possible_duplicate_count: number; review_recommended: boolean; message: string }>(`/reports/${id}/duplicate-hint`),
  requestEscalation: (id: number, urgency: "normal" | "high" | "critical", reason: string) => request<{ id: number; status: string; notice: string }>(`/reports/${id}/escalations`, { method: "POST", body: JSON.stringify({ urgency, reason }) }),
  submitReportFeedback: (id: number, rating: number, comment?: string) => request<{ id: number; report_id: number; rating: number; comment: string | null }>(`/reports/${id}/feedback`, { method: "POST", body: JSON.stringify({ rating, comment }) }),
  openCommunitySocket: (communityCode: string) => new WebSocket(`${API_URL.replace(/^http:/, "ws:").replace(/^https:/, "wss:")}/api/v1/community-spaces/${encodeURIComponent(communityCode)}/live`),
  openLgaChatSocket: (lgaCode: string) => new WebSocket(`${API_URL.replace(/^http:/, "ws:").replace(/^https:/, "wss:")}/api/v1/community-spaces/lgas/${encodeURIComponent(lgaCode)}/live`),
  lgaChatMembership: (lgaCode: string) => request<{ room_code: string; lga_code: string; lga_name: string; is_member: boolean; joined_at: string | null }>(`/community-spaces/lgas/${encodeURIComponent(lgaCode)}/chat/membership`),
  joinLgaChat: (lgaCode: string) => request<{ room_code: string; lga_code: string; lga_name: string; is_member: boolean; joined_at: string }>(`/community-spaces/lgas/${encodeURIComponent(lgaCode)}/chat/membership`, { method: "POST" }),
  leaveLgaChat: (lgaCode: string) => request<{ room_code: string; is_member: boolean }>(`/community-spaces/lgas/${encodeURIComponent(lgaCode)}/chat/membership`, { method: "DELETE" }),
  lgaChatMessages: (lgaCode: string, beforeId?: number) => request<CommunityChatMessage[]>(`/community-spaces/lgas/${encodeURIComponent(lgaCode)}/chat/messages${beforeId ? `?before_id=${beforeId}` : ""}`),
  sendLgaChatMessage: (lgaCode: string, body: string) => request<CommunityChatMessage>(`/community-spaces/lgas/${encodeURIComponent(lgaCode)}/chat/messages`, { method: "POST", body: JSON.stringify({ body }) }),
  uploadLgaChatPhoto: (lgaCode: string, file: File, body = "") => { const form = new FormData(); form.append("file", file); form.append("body", body); return request<CommunityChatMessage>(`/community-spaces/lgas/${encodeURIComponent(lgaCode)}/chat/messages/image`, { method: "POST", body: form }); },
  downloadLgaChatPhoto: (lgaCode: string, messageId: number) => requestBlob(`/community-spaces/lgas/${encodeURIComponent(lgaCode)}/chat/messages/${messageId}/image`),
  communityChatMessages: (communityCode: string, beforeId?: number) => request<CommunityChatMessage[]>(`/community-spaces/${encodeURIComponent(communityCode)}/chat/messages${beforeId ? `?before_id=${beforeId}` : ""}`),
  sendCommunityChatMessage: (communityCode: string, body: string) => request<CommunityChatMessage>(`/community-spaces/${encodeURIComponent(communityCode)}/chat/messages`, { method: "POST", body: JSON.stringify({ body }) }),
  uploadCommunityChatPhoto: (communityCode: string, file: File, body = "") => { const form = new FormData(); form.append("file", file); form.append("body", body); return request<CommunityChatMessage>(`/community-spaces/${encodeURIComponent(communityCode)}/chat/messages/image`, { method: "POST", body: form }); },
  downloadCommunityChatPhoto: (communityCode: string, messageId: number) => requestBlob(`/community-spaces/${encodeURIComponent(communityCode)}/chat/messages/${messageId}/image`),
  communityMembership: (communityCode: string) => request<{ community_code: string; is_member: boolean; joined_at: string | null }>(`/community-spaces/${encodeURIComponent(communityCode)}/membership`),
  joinCommunity: (communityCode: string) => request<{ community_code: string; is_member: boolean; joined_at: string }>(`/community-spaces/${encodeURIComponent(communityCode)}/membership`, { method: "POST" }),
  leaveCommunity: (communityCode: string) => request<{ community_code: string; is_member: boolean }>(`/community-spaces/${encodeURIComponent(communityCode)}/membership`, { method: "DELETE" }),
  reportCommunityContent: (target_type: "post" | "comment", target_id: number, reason: string, details?: string) => request<{ id: number; status: string; message: string }>("/community-moderation/reports", { method: "POST", body: JSON.stringify({ target_type, target_id, reason, details }) }),
  communityContentReports: (status = "open") => request<{ items: CommunityContentReportItem[] }>(`/community-moderation/reports?status=${encodeURIComponent(status)}`),
  reviewCommunityContentReport: (id: number, status: "actioned" | "dismissed", moderator_note: string) => request<{ id: number; status: string; target_hidden: boolean }>(`/community-moderation/reports/${id}`, { method: "PATCH", body: JSON.stringify({ status, moderator_note }) }),
  convertCommunityPostToReport: (postId: number, payload: { title?: string; category: string; address: string }) => request<{ report_id: number; title: string; status: string; location: string; community_code: string }>(`/community-spaces/posts/${postId}/convert-to-report`, { method: "POST", body: JSON.stringify(payload) }),
  communityPostAttachments: (postId: number) => request<CommunityPostAttachment[]>(`/community-spaces/posts/${postId}/attachments`),
  uploadCommunityPostAttachment: (postId: number, file: File) => { const form = new FormData(); form.append("file", file); return request<CommunityPostAttachment>(`/community-spaces/posts/${postId}/attachments`, { method: "POST", body: form }); },
  downloadCommunityPostAttachment: (postId: number, attachmentId: number) => requestBlob(`/community-spaces/posts/${postId}/attachments/${attachmentId}`),
  publicCommunityFeed: (stateCode: string, lgaCode?: string) => request<PublicCommunityFeedPost[]>(`/community-spaces/public-feed?state_code=${encodeURIComponent(stateCode)}${lgaCode ? `&lga_code=${encodeURIComponent(lgaCode)}` : ""}`),
  publicCommunities: (stateCode: string, lgaCode: string) => request<{ code: string; name: string; ward_name: string; lga_code: string }[]>(`/community-spaces/public-communities?state_code=${encodeURIComponent(stateCode)}&lga_code=${encodeURIComponent(lgaCode)}`),
  communityPostMediaUrl: (postId: number, kind: "images" | "attachments", mediaId: number) => `${API_URL}/api/v1/community-spaces/posts/${postId}/${kind}/${mediaId}`,
  publicCommunityPost: (postId: number) => request<PublicCommunityPostDetail>(`/community-spaces/posts/${postId}`),
  publicCommunityPostComments: (postId: number) => request<CommunityPostComment[]>(`/community-spaces/posts/${postId}/comments`),
  addPublicCommunityPostComment: (postId: number, body: string, parentCommentId?: number) => request<CommunityPostComment>(`/community-spaces/posts/${postId}/comments`, { method: "POST", body: JSON.stringify({ body, parent_comment_id: parentCommentId ?? null }) }),
  likePublicCommunityPost: (postId: number) => request<{ post_id: number; viewer_has_liked: boolean; like_count: number }>(`/community-spaces/posts/${postId}/like`, { method: "POST" }),
  unlikePublicCommunityPost: (postId: number) => request<{ post_id: number; viewer_has_liked: boolean; like_count: number }>(`/community-spaces/posts/${postId}/like`, { method: "DELETE" }),
  recordPublicCommunityPostShare: (postId: number) => request<{ post_id: number; share_count: number; recorded: boolean }>(`/community-spaces/posts/${postId}/share`, { method: "POST" }),
  communityPosts: (communityCode: string) => request<CommunityPost[]>(`/community-spaces/${encodeURIComponent(communityCode)}/posts`),
  createCommunityPost: (communityCode: string, body: string, isAnnouncement = false) => request<CommunityPost>(`/community-spaces/${encodeURIComponent(communityCode)}/posts`, { method: "POST", body: JSON.stringify({ body, is_announcement: isAnnouncement }) }),
  communityPostComments: (postId: number) => request<CommunityPostComment[]>(`/community-spaces/posts/${postId}/comments`),
  communityPostImages: (postId: number) => request<CommunityPostImage[]>(`/community-spaces/posts/${postId}/images`),
  uploadCommunityPostImage: (postId: number, file: File) => { const form = new FormData(); form.append("file", file); return request<CommunityPostImage>(`/community-spaces/posts/${postId}/images`, { method: "POST", body: form }); },
  downloadCommunityPostImage: (postId: number, imageId: number) => requestBlob(`/community-spaces/posts/${postId}/images/${imageId}`),
  addCommunityPostComment: (postId: number, body: string) => request<CommunityPostComment>(`/community-spaces/posts/${postId}/comments`, { method: "POST", body: JSON.stringify({ body }) }),
  moderateCommunityPost: (postId: number, isHidden: boolean) => request<{ id: number; is_hidden: boolean }>(`/community-spaces/posts/${postId}/moderation`, { method: "PATCH", body: JSON.stringify({ is_hidden: isHidden }) }),
  communityListings: () => request<CommunityListing[]>("/community/listings"),
  createCommunityListing: (payload: { listing_type: "lost" | "found"; title: string; description: string; location_text: string; contact_instructions: string }) => request<CommunityListing>("/community/listings", { method: "POST", body: JSON.stringify(payload) }),
  publicServiceDirectory: () => request<ServiceDirectoryEntry[]>("/service-directory"),
  adminCommunityListings: () => request<AdminCommunityListing[]>("/admin/community/listings"),
  moderateCommunityListing: (id: number, moderation_status: "APPROVED" | "REJECTED") => request<{ id: number; moderation_status: string }>(`/admin/community/listings/${id}`, { method: "PATCH", body: JSON.stringify({ moderation_status }) }),
  createServiceDirectoryEntry: (payload: { name: string; category: string; description: string; address: string; phone?: string }) => request<ServiceDirectoryEntry>("/admin/service-directory", { method: "POST", body: JSON.stringify(payload) }),
  notifications: (unreadOnly = false) => request<NotificationItem[]>(`/notifications${unreadOnly ? "?unread_only=true" : ""}`),
  unreadNotificationCount: () => request<{ unread_count: number }>("/notifications/unread-count"),
  markNotificationRead: (id: number) => request<NotificationItem>(`/notifications/${id}/read`, { method: "PATCH" }),
  markAllNotificationsRead: () => request<{ message: string }>("/notifications/read-all", { method: "POST" }),
  adminNotificationDeliveries: () => request<NotificationDeliveryReport>("/admin/notification-deliveries"),
  preferences: () => request<Preferences>("/preferences"),
  updatePreferences: (payload: Pick<Preferences, "email_notifications" | "in_app_notifications" | "sms_notifications" | "preferred_language">) => request<Preferences>("/preferences", { method: "PUT", body: JSON.stringify(payload) }),
  requestPhoneVerification: (phone_number: string) => request<{ message: string }>("/preferences/phone/request-verification", { method: "POST", body: JSON.stringify({ phone_number }) }),
  verifyPhone: (code: string) => request<{ message: string }>("/preferences/phone/verify", { method: "POST", body: JSON.stringify({ code }) }),
  departmentPerformance: () => request<DepartmentPerformance>("/departments/me/performance"),
  departments: () => request<Department[]>("/departments"),
  departmentMembers: (departmentId: number) => request<DepartmentMember[]>(`/departments/${departmentId}/members`),
  assignReport: (reportId: number, departmentId: number, assignedToUserId: number | null, note?: string) => request(`/reports/${reportId}/assignments`, { method: "POST", body: JSON.stringify({ department_id: departmentId, assigned_to_user_id: assignedToUserId, note }) }),
  updateReportStatus: (reportId: number, nextStatus: string, message?: string) => request<Report>(`/reports/${reportId}/status`, { method: "PATCH", body: JSON.stringify({ status: nextStatus, message }) }),
  staffInvitations: () => request<{ items: { id: number; email: string; full_name: string; role: string; department_id: number | null; expires_at: string; accepted_at: string | null; revoked_at: string | null; status: string; created_at: string | null }[] }>("/admin/staff-invitations"),
  createStaffInvitation: (payload: { email: string; full_name: string; role: string; department_id: number | null; home_state_code?: string | null; home_lga_code?: string | null }) => request<{ id: number; email: string; role: string; department_id: number | null; expires_at: string; development_invitation_url?: string }>("/admin/staff-invitations", { method: "POST", body: JSON.stringify(payload) }),
  revokeStaffInvitation: (id: number) => request<{ id: number; status: string }>(`/admin/staff-invitations/${id}/revoke`, { method: "POST" }),
  acceptStaffInvitation: (token: string, password: string) => request<{ message: string; user_id: number }>("/staff-invitations/accept", { method: "POST", body: JSON.stringify({ token, password }) }),
};
