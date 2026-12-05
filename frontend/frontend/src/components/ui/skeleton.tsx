export function Skeleton({
  label = "Loading your space…",
}: {
  label?: string;
}) {
  return (
    <div className="loading-shell" role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      <div className="skeleton skeleton-heading" />
      <div className="skeleton skeleton-hero" />
      <div className="feature-columns">
        <div className="skeleton skeleton-card" />
        <div className="skeleton skeleton-card" />
      </div>
    </div>
  );
}
