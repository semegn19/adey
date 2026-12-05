import type { SVGProps } from "react";

/** Adey's gold flower inside a speech bubble; the parent supplies its label. */
export function AdeyChatIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true" focusable="false" {...props}>
      <path
        d="M8 4h16a5 5 0 0 1 5 5v11a5 5 0 0 1-5 5H12l-7 4v-6a5 5 0 0 1-2-4V9a5 5 0 0 1 5-5Z"
        stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"
      />
      <g fill="#E7B843">
        {Array.from({ length: 8 }, (_, i) => (
          <ellipse key={i} cx="16" cy="9.5" rx="1.7" ry="3.4" transform={`rotate(${i * 45} 16 14)`} />
        ))}
      </g>
      <circle cx="16" cy="14" r="2.8" fill="#704055" />
    </svg>
  );
}
