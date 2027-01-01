"use client";

import { useSearchParams } from "next/navigation";
import { use } from "react";

import { DocumentStudio } from "@/components/studio/document-studio";

type PageProps = {
  params: Promise<{ opportunityId: string }>;
};

export default function StudioOpportunityPage({ params }: PageProps) {
  const { opportunityId } = use(params);
  const searchParams = useSearchParams();
  const versionId = searchParams.get("version");

  return <DocumentStudio opportunityId={opportunityId} initialVersionId={versionId} />;
}