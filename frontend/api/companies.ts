// Key-gated public API for the companies dataset. External/programmatic
// consumers use this and must send a valid x-api-key header matching
// API_SECRET. The dashboard itself does NOT call this directly — see
// api/dashboard-companies.ts, which serves the same data server-side
// without exposing a key to the browser.
import type { VercelRequest, VercelResponse } from "@vercel/node";
import { timingSafeEqual } from "crypto";
import { readCompaniesJson } from "./_lib/companiesStore.js";

function isAuthorized(req: VercelRequest): boolean {
  const expected = process.env.API_SECRET;
  const provided = req.headers["x-api-key"];
  if (!expected || typeof provided !== "string" || provided.length !== expected.length) return false;
  return timingSafeEqual(Buffer.from(provided), Buffer.from(expected));
}

export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (!isAuthorized(req)) {
    res.status(401).json({ error: "Unauthorized. Provide a valid x-api-key header." });
    return;
  }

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
