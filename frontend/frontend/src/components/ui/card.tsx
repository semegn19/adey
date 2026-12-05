import type { HTMLAttributes } from "react";
export function Card({
  className = "",
  interactive = false,
  ...props
}: HTMLAttributes<HTMLDivElement> & { interactive?: boolean }) {
  return (
    <div
      {...props}
      className={`card ${interactive ? "card-interactive " : ""}${className}`.trim()}
    />
  );
}
