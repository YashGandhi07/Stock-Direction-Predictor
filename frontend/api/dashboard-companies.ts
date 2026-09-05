// Browser-facing proxy for the companies dataset. Called directly by the
// public dashboard (app.js) with no credentials — this function runs
// server-side and reads the data in-process, so there's no key to attach.
// Same-origin only: intended for this site's own frontend, not as a public
// API. See api/companies.ts for the key-gated version for external use.
import type { VercelRequest, VercelResponse } from "@vercel/node";
import { readCompaniesJson } from "./_lib/companiesStore.js";

export default async function handler(_req: VercelRequest, res: VercelResponse) {
  try {
    const { status, body } = await readCompaniesJson();
    res.setHeader("Content-Type", "application/json");
    res.setHeader("Cache-Control", "public, max-age=300, s-maxage=3600, stale-while-revalidate=86400");
    res.status(status).send(body);
  } catch (e) {
    console.error("companies read failed", e);
    res.status(500).json({ error: (e as Error).message });
  }
}
