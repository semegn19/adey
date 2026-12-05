"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useAuth } from "@/context/AuthContext";
import { useUiTranslation } from "@/context/LocaleContext";
import { ApiError, apiClient } from "@/lib/api-client";
import {
  authErrorMessage,
  passwordResetConfirmSchema,
  passwordResetRequestSchema,
  signInSchema,
  signUpSchema,
} from "@/lib/auth-validation";
import type { OrgTypeOption } from "@/types/phase5";
import { Button, ButtonLink } from "../ui/button";
import { Input } from "../ui/input";
import { PasswordInput } from "../ui/password-input";
import { Alert } from "../ui/alert";
import { Icon } from "../ui/icon";

type AccountMode = "personal" | "institution";

const DEMO_SIGNIN_PRESETS = [
  {
    key: "user",
    label: "Demo user",
    sublabel: "Fayda verified",
    email: "fayda.demo1@bruhenat.local",
    password: "BuddyDemo!2026",
    mode: "personal" as const,
  },
  {
    key: "professional",
    label: "Demo professional",
    sublabel: "Mekdes Alemu · Legal",
    email: "mekdes.legal@bruhenat.local",
    password: "ProDemo!2026",
    mode: "personal" as const,
  },
  {
    key: "institution",
    label: "Demo institution",
    sublabel: "Addis One-Stop Centre",
    email: "intake.addis.osc@bruhenat.local",
    password: "OrgDemo!2026",
    mode: "institution" as const,
  },
  {
    key: "policymaker",
    label: "Demo policymaker",
    sublabel: "Analytics & policy",
    email: "policymaker@bruhenat.local",
    password: "PolicyDemo!2026",
    mode: "personal" as const,
  },
] as const;

const ORG_TYPE_OPTIONS: readonly OrgTypeOption[] = [
  "one_stop_centre",
  "legal_aid",
  "health_facility",
  "shelter",
  "ngo",
  "police_unit",
  "other",
];

export function AuthForm({ mode }: { mode: "signin" | "signup" }) {
  const tr = useUiTranslation();
  const router = useRouter();
  const signingUp = mode === "signup";
  const auth = useAuth();
  const [accountMode, setAccountMode] = useState<AccountMode>("personal");
  const [method, setMethod] = useState<"email" | "phone">("email");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [passwordKey, setPasswordKey] = useState(0);
  const [recoveryStep, setRecoveryStep] = useState<"none" | "request" | "confirm">("none");
  const [recoveryNotice, setRecoveryNotice] = useState<string | null>(null);
  const inFlight = useRef(false);
  const banner = useRef<HTMLDivElement>(null);
  const busy =
    pending ||
    auth.status === "loading" ||
    (auth.status === "authenticated" && !auth.user?.isGuest);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const requestedMode = params.get("mode");
    const nextPath = params.get("next") ?? "";
    if (
      requestedMode === "institution" ||
      nextPath.startsWith("/dashboard/partner") ||
      nextPath.includes("apply=organization")
    ) {
      queueMicrotask(() => setAccountMode("institution"));
    }
  }, []);

  const isInstitution = accountMode === "institution";

  async function quickDemoLogin(preset: (typeof DEMO_SIGNIN_PRESETS)[number]) {
    if (inFlight.current || busy) return;
    setError(null);
    setErrors({});
    setAttempted(true);
    setPending(true);
    inFlight.current = true;
    try {
      await auth.login(
        { method: "email", email: preset.email, password: preset.password },
        { accountMode: preset.mode },
      );
    } catch (failure) {
      setError(authErrorMessage(failure instanceof ApiError ? failure.code : "unavailable"));
      requestAnimationFrame(() => banner.current?.focus());
    } finally {
      setPending(false);
      inFlight.current = false;
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || busy) return;
    const form = event.currentTarget;
    const rawForm = new FormData(form);
    const data = Object.fromEntries(rawForm);
    const result = (signingUp ? signUpSchema : signInSchema).safeParse({ ...data, method });
    const nextErrors: Record<string, string> = {};
    if (!result.success) {
      for (const issue of result.error.issues) nextErrors[String(issue.path[0])] ??= issue.message;
    }

    const orgName = String(rawForm.get("orgName") ?? "").trim();
    const orgType = String(rawForm.get("orgType") ?? "one_stop_centre") as OrgTypeOption;
    const region = String(rawForm.get("region") ?? "").trim();
    const zone = String(rawForm.get("zone") ?? "").trim();
    const woreda = String(rawForm.get("woreda") ?? "").trim();
    const publicPhone = String(rawForm.get("publicPhone") ?? "").trim();
    const publicHours = String(rawForm.get("publicHours") ?? "").trim();
    const publicAddress = String(rawForm.get("publicAddress") ?? "").trim();
    const verificationContactNotes = String(rawForm.get("verificationContactNotes") ?? "").trim();
    const evidenceFile = rawForm.get("evidenceFile");

    if (signingUp && isInstitution) {
      if (orgName.length < 2) nextErrors.orgName = "Enter the institution name (at least 2 characters).";
      if (region.length < 2) nextErrors.region = "Enter the institution region (at least 2 characters).";
      if (verificationContactNotes.length < 3) {
        nextErrors.verificationContactNotes = "Provide contact notes so a human verifier can confirm your institution.";
      }
    }

    setError(null);
    if (!result.success || Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      const first = form.elements.namedItem(Object.keys(nextErrors)[0]);
      if (first instanceof HTMLElement) first.focus();
      return;
    }

    setErrors({});
    setAttempted(true);
    setPending(true);
    inFlight.current = true;
    try {
      // Confirmation stays in the form; the API accepts only credential fields.
      const credentials = result.data.method === "email"
        ? { method: "email" as const, email: result.data.email, password: result.data.password }
        : { method: "phone" as const, phoneNumber: result.data.phoneNumber, password: result.data.password };
      if (signingUp && isInstitution) {
        await auth.register(
          { ...credentials, displayName: String(data.displayName ?? "").trim() || orgName },
          { redirectTo: false },
        );
        const publicContactInfo: Record<string, unknown> = {};
        if (publicPhone) publicContactInfo.phone = publicPhone;
        if (credentials.method === "email") publicContactInfo.email = credentials.email;
        if (publicHours) publicContactInfo.hours = publicHours;
        if (publicAddress) publicContactInfo.address = publicAddress;

        const applied = await apiClient.verification.applyOrganization({
          name: orgName,
          orgType,
          region,
          zone: zone || null,
          woreda: woreda || null,
          publicContactInfo,
          verificationContactNotes,
        });
        if (evidenceFile instanceof File && evidenceFile.size > 0) {
          await apiClient.verification
            .uploadEvidence(applied.application.id, evidenceFile, "registration_certificate")
            .catch(() => {});
        }
        form.reset();
        setPasswordKey((value) => value + 1);
        router.replace("/dashboard/partner?registered=pending");
        router.refresh();
      } else if (signingUp) {
        await auth.register({ ...credentials, displayName: String(data.displayName ?? "").trim() });
        form.reset();
        setPasswordKey((value) => value + 1);
      } else {
        await auth.login(credentials, { accountMode });
        form.reset();
        setPasswordKey((value) => value + 1);
      }
    } catch (failure) {
      setError(authErrorMessage(failure instanceof ApiError ? failure.code : "unavailable"));
      requestAnimationFrame(() => banner.current?.focus());
    } finally {
      // Next can preserve this page between visits; never retain a completed loading state.
      setPending(false);
      inFlight.current = false;
    }
  }

  async function submitResetRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || busy) return;
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    const result = passwordResetRequestSchema.safeParse({ ...data, method });
    setError(null);
    setRecoveryNotice(null);
    if (!result.success) {
      const next: Record<string, string> = {};
      for (const issue of result.error.issues) next[String(issue.path[0])] ??= issue.message;
      setErrors(next);
      return;
    }
    setErrors({});
    setPending(true);
    inFlight.current = true;
    try {
      const payload = result.data.method === "email"
        ? { method: "email" as const, email: result.data.email }
        : { method: "phone" as const, phoneNumber: result.data.phoneNumber };
      const res = await apiClient.auth.requestPasswordReset(payload);
      setRecoveryNotice(res.message);
      setRecoveryStep("confirm");
    } catch (failure) {
      setError(authErrorMessage(failure instanceof ApiError ? failure.code : "unavailable"));
    } finally {
      setPending(false);
      inFlight.current = false;
    }
  }

  async function submitResetConfirm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || busy) return;
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    const result = passwordResetConfirmSchema.safeParse(data);
    setError(null);
    setRecoveryNotice(null);
    if (!result.success) {
      const next: Record<string, string> = {};
      for (const issue of result.error.issues) next[String(issue.path[0])] ??= issue.message;
      setErrors(next);
      return;
    }
    setErrors({});
    setPending(true);
    inFlight.current = true;
    try {
      await apiClient.auth.confirmPasswordReset({
        token: result.data.token,
        newPassword: result.data.newPassword,
      });
      form.reset();
      setPasswordKey((value) => value + 1);
      setRecoveryStep("none");
      setRecoveryNotice(tr("Password updated. Sign in with your new password."));
    } catch (failure) {
      setError(authErrorMessage(failure instanceof ApiError ? failure.code : "unavailable"));
    } finally {
      setPending(false);
      inFlight.current = false;
    }
  }

  if (!signingUp && recoveryStep !== "none") {
    return <>
      <span className="eyebrow">{tr("Account recovery")}</span>
      <h1>{recoveryStep === "request" ? tr("Reset your password") : tr("Enter recovery code")}</h1>
      <p className="auth-intro">
        {recoveryStep === "request"
          ? tr("Enter your email or phone number. Our response is identical whether or not an account exists.")
          : tr("Enter the recovery code you received and choose a new password.")}
      </p>
      {error && <Alert ref={banner} tabIndex={-1}>{tr(error)}</Alert>}
      {recoveryNotice && <p className="account-note" role="status">{tr(recoveryNotice)}</p>}
      {recoveryStep === "request" ? (
        <form onSubmit={submitResetRequest} noValidate aria-busy={pending}>
          <fieldset className="method-picker" disabled={pending}>
            <legend className="sr-only">{tr("Reset password using")}</legend>
            {(["email", "phone"] as const).map((value) => (
              <label key={value}>
                <input
                  type="radio"
                  name="method"
                  value={value}
                  checked={method === value}
                  onChange={() => { setMethod(value); setErrors({}); setError(null); }}
                />
                <span>{value === "email" ? tr("Email address") : tr("Phone number")}</span>
              </label>
            ))}
          </fieldset>
          {method === "email"
            ? <Input key="reset-email" id="email" name="email" label={tr("Email address")} type="email" inputMode="email" autoCapitalize="none" spellCheck={false} placeholder="you@example.com" required disabled={pending} error={errors.email ? tr(errors.email) : undefined} />
            : <Input key="reset-phone" id="phoneNumber" name="phoneNumber" label={tr("Phone number")} type="tel" inputMode="tel" placeholder="+251911234567" required disabled={pending} error={errors.phoneNumber ? tr(errors.phoneNumber) : undefined} />}
          <Button type="submit" className="button-full" loading={pending}>{tr("Request recovery code")}</Button>
          <p className="auth-switch">
            <Button type="button" variant="quiet" onClick={() => { setRecoveryStep("confirm"); setErrors({}); setError(null); }}>{tr("I already have a recovery code")}</Button>
          </p>
        </form>
      ) : (
        <form onSubmit={submitResetConfirm} noValidate aria-busy={pending}>
          <Input id="token" name="token" label={tr("Recovery code")} autoComplete="one-time-code" required disabled={pending} error={errors.token ? tr(errors.token) : undefined} />
          <PasswordInput id="newPassword" name="newPassword" label={tr("New password")} autoComplete="new-password" hint={tr("Use 12–128 characters.")} required disabled={pending} error={errors.newPassword ? tr(errors.newPassword) : undefined} />
          <PasswordInput id="confirmPassword" name="confirmPassword" label={tr("Confirm new password")} autoComplete="new-password" required disabled={pending} error={errors.confirmPassword ? tr(errors.confirmPassword) : undefined} />
          <Button type="submit" className="button-full" loading={pending}>{tr("Update password")}</Button>
        </form>
      )}
      <p className="auth-switch">
        <Button type="button" variant="quiet" onClick={() => { setRecoveryStep("none"); setErrors({}); setError(null); }}>{tr("Back to sign in")}</Button>
      </p>
    </>;
  }

  return <>
    <span className="eyebrow">
      {signingUp
        ? isInstitution
          ? tr("Partner & institutional access")
          : tr("Make a little space for you")
        : isInstitution
          ? tr("Partner & institutional access")
          : tr("Your space is here")}
    </span>
    <h1>
      {signingUp
        ? isInstitution
          ? tr("Register your institution.")
          : tr("Let’s grow together.")
        : isInstitution
          ? tr("Institutional sign in.")
          : tr("Welcome back.")}
    </h1>
    <p className="auth-intro">
      {signingUp
        ? isInstitution
          ? tr("Register your partner organization. Applications enter a Pending state until verified by a human reviewer.")
          : tr("Start with an account. Share only what feels right for you.")
        : isInstitution
          ? tr("Sign in with your organization’s intake email or phone number to register professionals, answer requests, view feedback, publish guides, and update your profile.")
          : tr("Sign in to your Adey account with your email or phone number (for community members, registered professionals, and policymakers).")}
    </p>
    {recoveryNotice && <p className="account-note" role="status">{tr(recoveryNotice)}</p>}
    <form onSubmit={submit} noValidate aria-busy={busy}>
      <fieldset className="method-picker account-type-picker" disabled={busy}>
        <legend className="sr-only">{tr("Account type")}</legend>
        {(
          signingUp
            ? ([
                ["personal", "Personal account"],
                ["institution", "Institution / partner"],
              ] as const)
            : ([
                ["personal", "Personal"],
                ["institution", "Institution"],
              ] as const)
        ).map(([value, label]) => (
          <label key={value}>
            <input
              type="radio"
              name="accountMode"
              value={value}
              checked={accountMode === value}
              onChange={() => {
                setAccountMode(value);
                setErrors({});
                setError(null);
              }}
            />
            <span>{tr(label)}</span>
          </label>
        ))}
      </fieldset>
      <fieldset className="method-picker" disabled={busy}>
        <legend className="sr-only">{signingUp ? tr("Create an account using") : tr("Sign in using")}</legend>
        {(["email", "phone"] as const).map((value) => <label key={value}><input type="radio" name="method" value={value} checked={method === value} onChange={() => { setMethod(value); setErrors({}); setError(null); }} /><span>{value === "email" ? tr("Email address") : tr("Phone number")}</span></label>)}
      </fieldset>
      {error && <Alert ref={banner} tabIndex={-1}>{tr(error)}</Alert>}
      {!error && !attempted && auth.status === "error" && auth.error && <Alert>{signingUp ? tr("We couldn’t check your session. You can still try creating an account below.") : tr("We couldn’t check your session. You can still try signing in below.")}</Alert>}

      {signingUp && isInstitution && (
        <>
          <Input id="orgName" name="orgName" label={tr("Institution name")} placeholder={tr("Addis Women Support Centre")} required maxLength={200} disabled={busy} error={errors.orgName ? tr(errors.orgName) : undefined} />
          <div className="field">
            <label htmlFor="orgType">{tr("Organization type")}</label>
            <select id="orgType" name="orgType" className="input" defaultValue="one_stop_centre" disabled={busy}>
              {ORG_TYPE_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>{tr.label(opt)}</option>
              ))}
            </select>
          </div>
          <Input id="region" name="region" label={tr("Region")} placeholder={tr("Addis Ababa")} required maxLength={100} disabled={busy} error={errors.region ? tr(errors.region) : undefined} />
          <Input id="zone" name="zone" label={tr("Zone / subcity (optional)")} maxLength={100} disabled={busy} />
          <Input id="woreda" name="woreda" label={tr("Woreda (optional)")} maxLength={100} disabled={busy} />
          <Input id="publicPhone" name="publicPhone" label={tr("Public phone (optional)")} type="tel" maxLength={64} disabled={busy} />
          <Input id="publicHours" name="publicHours" label={tr("Operating hours (optional)")} placeholder={tr("Mon–Fri 8:30–17:00")} maxLength={200} disabled={busy} />
          <Input id="publicAddress" name="publicAddress" label={tr("Public address (optional)")} maxLength={250} disabled={busy} />
          <div className="field">
            <label htmlFor="verificationContactNotes">{tr("Verification contact notes")}</label>
            <textarea
              id="verificationContactNotes"
              name="verificationContactNotes"
              className="input"
              rows={3}
              required
              maxLength={500}
              disabled={busy}
              aria-invalid={Boolean(errors.verificationContactNotes) || undefined}
              placeholder={tr("Name, role, and phone/email of the official verifier contact")}
            />
            {errors.verificationContactNotes && <p className="field-error">{tr(errors.verificationContactNotes)}</p>}
          </div>
          <div className="field">
            <label htmlFor="evidenceFile">{tr("Supporting registration document (optional)")}</label>
            <input
              id="evidenceFile"
              name="evidenceFile"
              type="file"
              className="input"
              accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
              disabled={busy}
            />
          </div>
        </>
      )}

      {signingUp && (
        <Input
          id="displayName"
          name="displayName"
          label={isInstitution ? tr("Admin contact name (optional)") : tr("What should we call you? (optional)")}
          hint={isInstitution ? tr("Used as your intake desk handle.") : tr("A nickname is welcome. You don’t need to use your full name.")}
          autoComplete="nickname"
          maxLength={80}
          disabled={busy}
          error={errors.displayName ? tr(errors.displayName) : undefined}
        />
      )}

      {method === "email"
        ? <Input key="email" id="email" name="email" label={isInstitution ? tr("Institutional email") : tr("Email address")} type="email" autoComplete="username" inputMode="email" autoCapitalize="none" spellCheck={false} placeholder={isInstitution ? "intake@organization.org" : "you@example.com"} required disabled={busy} error={errors.email ? tr(errors.email) : undefined} />
        : <Input key="phone" id="phoneNumber" name="phoneNumber" label={isInstitution ? tr("Institutional phone number") : tr("Phone number")} type="tel" autoComplete="username" inputMode="tel" placeholder="+251911234567" hint={tr("Include your country code, with no spaces (for example, +251).")} required disabled={busy} error={errors.phoneNumber ? tr(errors.phoneNumber) : undefined} />}
      <PasswordInput key={`password-${passwordKey}`} id="password" name="password" label={tr("Password")} autoComplete={signingUp ? "new-password" : "current-password"} hint={signingUp ? tr("Use 12–128 characters. A few unrelated words can be easier to remember.") : undefined} required disabled={busy} error={errors.password ? tr(errors.password) : undefined} />
      {signingUp && <PasswordInput key={`confirm-${passwordKey}`} id="confirmPassword" name="confirmPassword" label={tr("Confirm password")} autoComplete="new-password" required disabled={busy} error={errors.confirmPassword ? tr(errors.confirmPassword) : undefined} />}
      {signingUp && (
        <p className="account-note">
          <Icon name="lock" />
          <span>
            {isInstitution
              ? tr("Your organization starts in Pending status until a human verifier approves your details and supporting document.")
              : tr("Creating an account stores your email or phone number and optional nickname. It does not share your location or send a support request.")}
          </span>
        </p>
      )}
      {!signingUp && isInstitution && (
        <p className="account-note">
          <Icon name="lock" />
          <span>{tr("Institutional accounts open the partner workspace directly and stay isolated from private survivor diaries or community posts.")}</span>
        </p>
      )}
      <Button type="submit" className="button-full" loading={busy}>
        {pending
          ? (signingUp ? tr("Creating your account…") : tr("Signing you in…"))
          : auth.status === "authenticated" && !auth.user?.isGuest
            ? tr("Opening your space…")
            : auth.status === "loading"
              ? tr("Checking your session…")
              : signingUp
                ? isInstitution
                  ? tr("Register institution (pending verification)")
                  : tr("Create account")
                : isInstitution
                  ? tr("Sign in to institutional workspace")
                  : tr("Sign in")}
        {!busy && <Icon name="arrow" />}
      </Button>
      <span className="sr-only" role="status">{pending ? tr("Please wait while we complete your request.") : ""}</span>
    </form>
    <ButtonLink href="/dashboard" variant="secondary" className="button-full auth-guest-access">
      {tr("Continue without signing in")}
    </ButtonLink>
    {!signingUp && (
      <section className="demo-quick-signin" aria-label={tr("Quick demo sign-in")}>
        <span className="demo-quick-title">{tr("Quick demo sign-in (seeded showcase)")}</span>
        <div className="demo-quick-grid">
          {DEMO_SIGNIN_PRESETS.map((preset) => (
            <button
              key={preset.key}
              type="button"
              className="demo-quick-btn"
              disabled={busy}
              onClick={() => void quickDemoLogin(preset)}
            >
              <strong>{tr(preset.label)}</strong>
              <span>{tr(preset.sublabel)}</span>
            </button>
          ))}
        </div>
      </section>
    )}
    {!signingUp && (
      <p className="auth-switch">
        <Button type="button" variant="quiet" onClick={() => { setRecoveryStep("request"); setRecoveryNotice(null); setErrors({}); setError(null); }}>{tr("Forgot password?")}</Button>
      </p>
    )}
    {!signingUp && isInstitution ? (
      <p className="auth-switch">
        {tr("New partner organization?")}{" "}
        <Link href="/signup?mode=institution">
          {tr("Register your institution")}
        </Link>
      </p>
    ) : (
      <p className="auth-switch">
        {signingUp ? tr("Already have an account?") : tr("New to Adey?")}{" "}
        <Link href={signingUp ? (isInstitution ? "/signin?mode=institution" : "/signin") : "/signup"}>
          {signingUp ? tr("Sign in") : tr("Create an account")}
        </Link>
      </p>
    )}
    <p className="privacy-note">{tr("Using a shared device? Sign out when you’re done.")}</p>
  </>;
}
