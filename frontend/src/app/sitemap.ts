import type { MetadataRoute } from "next";
import type { Subject } from "@/lib/types";
import { api } from "@/lib/api";
import { SITE_URL } from "@/lib/config";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const staticRoutes = [
    "",
    "/papers",
    "/advice",
    "/faculty",
  ];

  const pages: MetadataRoute.Sitemap = staticRoutes.map((route) => ({
    url: `${SITE_URL}${route}`,
  }));

  try {
    const subjects = await api<Subject[]>("/subjects", {
      cache: "no-store",
    });

    pages.push(
      ...subjects.map((subject) => ({
        url: `${SITE_URL}/subjects/${subject.id}`,
      })),
    );
  } catch {
    // Keep static pages available if the subjects API is unavailable.
  }

  return pages;
}