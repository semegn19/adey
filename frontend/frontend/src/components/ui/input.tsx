import type { InputHTMLAttributes, ReactNode } from "react";
export interface InputProps extends InputHTMLAttributes<HTMLInputElement> { id: string; label: string; hint?: string; error?: string; trailing?: ReactNode }
export function Input({ id, label, hint, error, trailing, className = "", "aria-describedby": describedBy, ...props }: InputProps) {
  const description = [hint && `${id}-hint`, error && `${id}-error`, describedBy].filter(Boolean).join(" ") || undefined;
  return <div className="field"><label htmlFor={id}>{label}</label><div className={`input-wrap ${trailing ? "input-with-action" : ""}`}><input {...props} id={id} className={`input ${className}`} aria-invalid={error ? true : undefined} aria-describedby={description} />{trailing}</div>{hint && <p className="field-hint" id={`${id}-hint`}>{hint}</p>}{error && <p className="field-error" id={`${id}-error`}>{error}</p>}</div>;
}
