import Link from "next/link";
import type { ButtonHTMLAttributes, ComponentProps } from "react";
import { Spinner } from "./spinner";
type Variant = "primary" | "secondary" | "quiet";
export function Button({ variant = "primary", loading = false, disabled, className = "", children, type = "button", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  return <button {...props} type={type} className={`button button-${variant} ${className}`} disabled={disabled || loading} aria-busy={loading || undefined}>{loading && <Spinner />}{children}</button>;
}
export function ButtonLink({ variant = "primary", className = "", ...props }: ComponentProps<typeof Link> & { variant?: Variant }) {
  return <Link {...props} className={`button button-${variant} ${className}`} />;
}
