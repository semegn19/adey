import { Suspense } from "react";
import { connection } from "next/server";
import { notFound } from "next/navigation";
import { previewEnabled } from "@/lib/preview";
import { PreviewStart } from "@/components/preview-start";
import { Skeleton } from "@/components/ui/skeleton";
async function Entry() {
  await connection();
  if (!previewEnabled()) notFound();
  return <PreviewStart />;
}
export default function PreviewPage() {
  return (
    <Suspense fallback={<Skeleton />}>
      <Entry />
    </Suspense>
  );
}
