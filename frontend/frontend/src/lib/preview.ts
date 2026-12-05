import "server-only";

/** Local UI review only. Never removes authentication from a deployed API. */
export function previewEnabled() {
  return (
    process.env.NODE_ENV === "development" &&
    process.env.ADEY_UI_PREVIEW === "true"
  );
}
