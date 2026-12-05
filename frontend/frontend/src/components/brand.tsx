import Image from "next/image";
import Link from "next/link";
export function Brand({ label = "Adey home" }: { label?: string }) {
  return <Link href="/" className="brand" aria-label={label}><Image src="/adey-symbol.svg" alt="" width={40} height={40} priority /><span>adey<span className="brand-dot">.</span></span></Link>;
}
export function Bloom({ className = "" }: { className?: string }) {
  return <svg className={`bloom ${className}`} viewBox="0 0 240 240" fill="none" aria-hidden="true">{Array.from({ length: 8 }, (_, index) => <ellipse key={index} cx="120" cy="66" rx="28" ry="58" transform={`rotate(${index * 45} 120 120)`} fill="currentColor" />)}<circle cx="120" cy="120" r="30" fill="#533246" /><path d="M105 122c-7-12 10-22 15-9 9-12 24 0 14 11l-14 12Z" fill="#FFF6E7" /></svg>;
}

export type ReadingArtKind = "body" | "mind" | "relationships" | "life";
export type HomeSlideArtKind = "flower" | "walk" | "book" | "chat" | "heart" | "phone";

export function readingArtKind(tags: string[], index = 0): ReadingArtKind {
  for (const tag of tags) {
    const clean = tag.trim().toLowerCase();
    if (clean === "body" || clean === "health") return "body";
    if (clean === "mind" || clean === "wellbeing" || clean === "emotional" || clean === "healing") {
      return "mind";
    }
    if (clean === "relationships") {
      return "relationships";
    }
    if (clean === "life" || clean === "digital" || clean === "financial") {
      return "life";
    }
  }
  const cycle: ReadingArtKind[] = ["body", "mind", "relationships", "life"];
  return cycle[index % cycle.length];
}

export function HomeSlideArt({ kind }: { kind: HomeSlideArtKind }) {
  if (kind === "flower") {
    return (
      <svg viewBox="0 0 300 280" fill="none" aria-hidden="true">
        <path
          d="M105 300c-30-70 17-147 77-224M174 283c-7-46 22-112 58-143"
          stroke="#a0a077"
          strokeWidth="3"
        />
        <path d="M132 216c-52-6-64-48-57-73 39 0 60 27 57 73Z" fill="#c1c7a1" />
        <path d="M164 175c48-15 63-51 52-72-32 3-55 37-52 72Z" fill="#9da988" />
        <path d="M180 242c53-9 67-30 67-54-39-4-64 23-67 54Z" fill="#b4bd91" />
        <path d="M111 269c-49-4-69-38-62-63 38 2 61 25 62 63Z" fill="#adb58e" />
        <Petals cx={184} cy={76} r={65} color="#e0ad45" center="#87673f" />
        <Petals cx={235} cy={147} r={36} color="#eee1ad" center="#aa8b54" />
        <Petals cx={79} cy={200} r={29} color="#fcf7e3" center="#c2a776" />
        <path
          d="M179 72c4-5 12-3 11 3-2 7-8 10-8 10s-10-6-9-11c1-5 5-6 6-2"
          fill="#f7e8bd"
        />
        <path d="m53 60 3-9 4 9 9 3-9 3-4 9-3-9-9-3Z" fill="#d4b46b" />
        <circle cx="261" cy="48" r="3" fill="#d4b46b" />
        <circle cx="33" cy="143" r="2" fill="#d4b46b" />
      </svg>
    );
  }
  if (kind === "walk") {
    return (
      <svg viewBox="0 0 240 240" fill="none" aria-hidden="true">
        <circle cx="120" cy="120" r="100" fill="#e1e8d7" />
        <path
          d="M40 210c80-35 15-75 145-160"
          stroke="#fcfaf1"
          strokeWidth="25"
          strokeLinecap="round"
        />
        <circle cx="90" cy="65" r="14" fill="#9f6e50" />
        <circle cx="147" cy="85" r="13" fill="#77503e" />
        <path d="m82 91-9 47 33 9 8-46Z" fill="#a084ab" />
        <path d="m139 111-5 40 31 7 5-37Z" fill="#c3a269" />
        <path
          d="m78 139-16 45m39-38 17 39m20-34-11 45m33-39 13 38"
          stroke="#6e5a51"
          strokeWidth="10"
          strokeLinecap="round"
        />
        <path
          d="m82 101-25 25m53-17 20 23 15-13m21 8 18 20"
          stroke="#9f6e50"
          strokeWidth="9"
          strokeLinecap="round"
        />
        <Petals cx={191} cy={43} r={24} color="#e9c56b" center="#997642" />
      </svg>
    );
  }
  const symbolPaths: Record<"book" | "chat" | "heart" | "phone", string> = {
    book: "M12 6C9 3 5 3 2 4v15c4-1 7 0 10 2 3-2 6-3 10-2V4c-3-1-7-1-10 2Zm0 0v15",
    chat: "M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8v.5Z",
    heart: "M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z",
    phone: "M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 2 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92Z",
  };
  return (
    <svg viewBox="0 0 240 240" fill="none" aria-hidden="true">
      <circle cx="120" cy="120" r="93" fill="currentColor" opacity=".09" />
      <circle cx="120" cy="120" r="64" fill="#fffdf7" opacity=".9" />
      <g
        transform="translate(76 76) scale(3.7)"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d={symbolPaths[kind]} />
      </g>
      <Petals cx={188} cy={51} r={25} color="#e9c56b" center="#997642" />
      <path
        d="M43 165c-16-10-20-27-13-40 18 6 23 21 13 40Zm5 8c18-16 37-16 49-5-16 19-34 20-49 5Z"
        fill="#a7b493"
      />
      <circle cx="185" cy="191" r="5" fill="#c6af87" />
    </svg>
  );
}

function Petals({
  cx,
  cy,
  r,
  color,
  center,
}: {
  cx: number;
  cy: number;
  r: number;
  color: string;
  center: string;
}) {
  return (
    <g transform={`translate(${cx} ${cy})`}>
      <g fill={color}>
        {Array.from({ length: 8 }, (_, i) => (
          <ellipse
            key={i}
            cx="0"
            cy={-r * 0.6}
            rx={r * 0.24}
            ry={r * 0.54}
            transform={`rotate(${i * 45})`}
          />
        ))}
      </g>
      <circle r={r * 0.27} fill={center} />
    </g>
  );
}

export function ReadingIllustration({
  kind,
  className = "reading-art",
}: {
  kind: ReadingArtKind;
  className?: string;
}) {
  if (kind === "body") {
    return (
      <svg
        className={className}
        viewBox="0 0 420 180"
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
      >
        <rect width="420" height="180" fill="#efded9" />
        <circle cx="330" cy="40" r="100" fill="#f4e8e0" />
        <path d="M70 200c4-70 31-102 78-102s80 34 84 102" fill="#af8178" />
        <path d="M118 97c-42-31-28-91 14-98 68-11 88 45 57 92l-12 35-56-4Z" fill="#584244" />
        <path d="M133 48c17 2 27-3 35-11 22 26 9 68-5 75v27l-31-4v-30c-17-12-18-38-12-49Z" fill="#bd8e70" />
        <path d="m155 74 6 8-7 1m-15-12h5m18-1h5" fill="none" stroke="#674b40" strokeWidth="2" strokeLinecap="round" />
        <path d="M145 94c6 3 10 2 14-1" fill="none" stroke="#8b5349" strokeWidth="2" />
        <path d="M133 128c-8 25 42 31 43 5" fill="#bd8e70" />
        <path d="M292 182c-8-65 13-94 25-122m-18 72-33-28" fill="none" stroke="#a4aa87" strokeWidth="3" />
        <path d="M301 144c40-3 50-24 51-39-28-3-46 16-51 39m-9-24c-30 0-38-17-40-31 24-6 38 16 40 31" fill="#aab28d" />
        <Petals cx={320} cy={55} r={24} color="#fcf2d4" center="#c9a46e" />
        <path d="M55 43h19m-9-9v19" stroke="#c39b8d" strokeWidth="2" />
      </svg>
    );
  }
  if (kind === "mind") {
    return (
      <svg
        className={className}
        viewBox="0 0 420 180"
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
      >
        <rect width="420" height="180" fill="#e6eade" />
        <circle cx="84" cy="155" r="100" fill="#d8e0cd" />
        <path d="M258 180c-10-35-4-69 16-100m-15 58-37-19m38 33 39-30" fill="none" stroke="#91a382" strokeWidth="3" />
        <path d="M272 87c-13-29 0-45 15-51 15 21 5 39-15 51m-12 49c-33 7-50-8-52-27 25-10 43 5 52 27m1 22c24 8 47-12 46-37-24 0-42 17-46 37" fill="#a4b394" />
        <path d="M143 88c-21-40 8-70 40-65 37 5 39 44 17 69" fill="#493e39" />
        <path d="M153 55c17 3 21-9 25-13 22 13 27 29 16 45l-10 9v18h-23V92c-11-7-15-19-8-37Z" fill="#aa7657" />
        <path d="m161 69 5 1m16-1 5-1" stroke="#50392e" strokeWidth="2" strokeLinecap="round" />
        <path d="M172 84c4 1 7 0 9-2" fill="none" stroke="#754637" strokeWidth="2" />
        <path d="M140 108c-17 15-17 32-42 40l-14 16c47 9 64-21 70-28l2 29h43l-4-35c15 20 32 37 59 28l-8-15c-23-5-27-37-50-38l-12 9-23-2Z" fill="#b9a6c5" />
        <path d="M155 158c-39-3-70 12-68 27h152c-2-29-34-32-54-26" fill="#9b88a9" />
        <path d="m342 38 3-9 3 9 9 3-9 3-3 9-3-9-9-3Z" fill="#a8b39a" />
      </svg>
    );
  }
  if (kind === "life") {
    return (
      <svg
        className={className}
        viewBox="0 0 420 180"
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
      >
        <rect width="420" height="180" fill="#f5ead9" />
        <circle cx="96" cy="54" r="88" fill="#fbf3e6" />
        <circle cx="336" cy="134" r="95" fill="#eddcc4" />
        <path
          d="M158 178c6-52 38-82 88-82 54 0 82 32 86 82"
          fill="#c49d76"
        />
        <rect x="190" y="96" width="84" height="58" rx="12" fill="#fffdf8" />
        <path d="M232 96v58" stroke="#e2d1be" strokeWidth="2" />
        <path d="M202 114h20m-20 12h16m26-12h20m-20 12h18" stroke="#b9967a" strokeWidth="3" strokeLinecap="round" />
        <path
          d="M92 180c0-38 14-68 38-86"
          fill="none"
          stroke="#8fa181"
          strokeWidth="4"
          strokeLinecap="round"
        />
        <path d="M126 105c-26 2-38-12-40-26 22-4 36 10 40 26Z" fill="#a5b693" />
        <path d="M108 135c24 0 36-13 38-27-22-4-34 10-38 27Z" fill="#93a581" />
        <Petals cx={292} cy={56} r={30} color="#e6b858" center="#8f6b3d" />
        <Petals cx={74} cy={46} r={18} color="#dfa1ab" center="#854b58" />
        <circle cx="356" cy="48" r="4" fill="#d1a965" />
      </svg>
    );
  }
  return (
    <svg
      className={className}
      viewBox="0 0 420 180"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      <rect width="420" height="180" fill="#eee5f2" />
      <circle cx="320" cy="130" r="100" fill="#e5d8eb" />
      <path d="M90 190c2-67 28-93 60-93s63 39 61 93" fill="#bba2c1" />
      <path d="M227 190c0-59 18-93 48-93 41 0 64 38 67 93" fill="#d1ad88" />
      <path d="M121 104c-28-36-25-80 13-85 42-10 65 34 41 80" fill="#4a3835" />
      <ellipse cx="148" cy="72" rx="25" ry="34" fill="#b87c5a" />
      <path d="M122 55c24-3 31-15 32-25 19 16 19 28 19 36" fill="#4a3835" />
      <path d="M137 97v22l24 1V97" fill="#b87c5a" />
      <path d="M245 103c-22-41-24-84 13-90 44-7 59 32 46 72l-5 20" fill="#3e302d" />
      <ellipse cx="274" cy="72" rx="25" ry="34" fill="#8d593f" />
      <path d="M247 53c16 0 25-7 34-24 12 16 17 28 19 35" fill="#3e302d" />
      <path d="M263 98v22l22 1V98" fill="#8d593f" />
      <path d="M141 78c3 3 6 3 10 0m116 0c4 3 8 3 11 0" fill="none" stroke="#664331" strokeWidth="2" />
      <path d="M172 133c18 17 21 32 43 20l28-19" stroke="#b87c5a" strokeWidth="14" strokeLinecap="round" fill="none" />
      <Petals cx={56} cy={45} r={20} color="#e8c76b" center="#937144" />
    </svg>
  );
}
