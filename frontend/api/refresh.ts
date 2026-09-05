import type { VercelRequest, VercelResponse } from "@vercel/node";
import { fetchAllCompanies } from "./_lib/fetchCompanies.js";
import { getSql } from "./_lib/db.js";

export default async function handler(req: VercelRequest, res: VercelResponse) {
  const authHeader = req.headers.authorization;
  const isCron = authHeader === `Bearer ${process.env.CRON_SECRET}`;
  const isManual = process.env.CRON_SECRET && req.query.secret === process.env.CRON_SECRET;
  if (!isCron && !isManual) {
    res.status(401).json({ error: "Unauthorized" });
    return;
  }

  try {
    const companies = await fetchAllCompanies();
    if (!companies.length) {
      res.status(502).json({ error: "No company data fetched" });
      return;
    }

    const sql = getSql();
    for (const c of companies) {
      await sql`
        INSERT INTO companies (
          ticker, name, domain, exchange, color, initial,
          last_price, change, change_pct, as_of,
          ranges, key_stats, financials, debt_coverage, upcoming_earnings, news,
          updated_at
        ) VALUES (
          ${c.ticker}, ${c.name}, ${c.domain}, ${c.exchange}, ${c.color}, ${c.initial},
          ${c.lastPrice}, ${c.change}, ${c.changePct}, ${c.asOf},
          ${JSON.stringify(c.ranges)}, ${JSON.stringify(c.keyStats)}, ${JSON.stringify(c.financials)},
          ${JSON.stringify(c.debtCoverage)}, ${JSON.stringify(c.upcomingEarnings)}, ${JSON.stringify(c.news)},
          now()
        )
        ON CONFLICT (ticker) DO UPDATE SET
          name = EXCLUDED.name,
          domain = EXCLUDED.domain,
          exchange = EXCLUDED.exchange,
          color = EXCLUDED.color,
          initial = EXCLUDED.initial,
          last_price = EXCLUDED.last_price,
          change = EXCLUDED.change,
          change_pct = EXCLUDED.change_pct,
          as_of = EXCLUDED.as_of,
          ranges = EXCLUDED.ranges,
          key_stats = EXCLUDED.key_stats,
          financials = EXCLUDED.financials,
          debt_coverage = EXCLUDED.debt_coverage,
          upcoming_earnings = EXCLUDED.upcoming_earnings,
          news = EXCLUDED.news,
          updated_at = now()
      `;
    }

    res.status(200).json({ ok: true, count: companies.length, refreshedAt: new Date().toISOString() });
  } catch (e) {
    console.error("refresh failed", e);
    res.status(500).json({ error: (e as Error).message });
  }
}
