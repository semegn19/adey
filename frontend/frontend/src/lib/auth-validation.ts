import { z } from "zod";
// Match the API contract, including normalization and length limits.
const email = z.string().trim().toLowerCase().max(254, "Use an email address with 254 characters or fewer.").regex(/^[^\s@]+@[^\s@]+\.[^\s@]+$/u, "Enter a valid email address.");
const phoneNumber = z.string().trim().regex(/^\+[1-9]\d{1,14}$/u, "Include your country code, with no spaces. For example, +251911234567.");
const password = z.string().min(1, "Enter your password.").max(128, "Use 128 characters or fewer.");
const registration = { displayName: z.string().trim().max(80, "Use 80 characters or fewer.").optional(), password: password.min(12, "Use at least 12 characters for your password."), confirmPassword: z.string() };
export const signInSchema = z.discriminatedUnion("method", [z.object({ method: z.literal("email"), email, password }), z.object({ method: z.literal("phone"), phoneNumber, password })]);
export const signUpSchema = z.discriminatedUnion("method", [z.object({ method: z.literal("email"), email, ...registration }), z.object({ method: z.literal("phone"), phoneNumber, ...registration })]).refine(data => data.password === data.confirmPassword, { message: "Your passwords don’t match.", path: ["confirmPassword"] });
export const passwordResetRequestSchema = z.discriminatedUnion("method", [z.object({ method: z.literal("email"), email }), z.object({ method: z.literal("phone"), phoneNumber })]);
export const passwordResetConfirmSchema = z.object({
  token: z.string().trim().min(16, "Enter the full recovery code.").max(512, "Recovery code is too long."),
  newPassword: password.min(12, "Use at least 12 characters for your password."),
  confirmPassword: z.string(),
}).refine(data => data.newPassword === data.confirmPassword, { message: "Your passwords don’t match.", path: ["confirmPassword"] });
export function authErrorMessage(code: string): string {
  switch (code) {
    case "backend_unavailable": return "We couldn’t reach the server yet. Check your connection, then try again.";
    case "invalid_credentials": return "We couldn’t sign you in. Check your email or phone number and password, then try again.";
    case "registration_unavailable": return "We couldn’t create an account with those details. If you already have an account, try signing in.";
    case "reauth_required": return "Please enter your current password to confirm this sensitive action.";
    case "invalid_duress_pin": return "Current duress PIN is incorrect or missing.";
    case "invalid_reset_token": return "That recovery code is invalid or expired. Request a new one and try again.";
    case "try_later": return "Too many attempts. Please wait 15 minutes before trying again.";
    case "timeout": case "network_error": return "We couldn’t connect. Check your connection and try again.";
    case "invalid_email": return "Check your email address and try again.";
    case "invalid_phone_number": return "Check your phone number, including the country code, and try again.";
    case "invalid_registration": case "invalid_request": return "Check your details and try again.";
    case "auth_operation_in_progress": return "Another sign-in request is still finishing. Please try again in a moment.";
    default: return "We couldn’t complete that right now. Please try again in a moment.";
  }
}
