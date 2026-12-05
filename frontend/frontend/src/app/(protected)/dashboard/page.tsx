import { FeatureRouter } from "@/components/features/feature-router";
// This account workspace waits for authenticated client data before rendering.
export const instant = false;
export default function DashboardPage() {
  return <FeatureRouter />;
}
