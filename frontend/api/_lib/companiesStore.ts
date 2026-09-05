import { getSql } from "./db.js";

function mapRow(row: Record<string, unknown>) {
  return {
    ticker: row.ticker,
    name: row.name,
    domain: row.domain,
    exchange: row.exchange,
    color: row.color,
    initial: row.initial,
    lastPrice: Number(row.last_price),
    change: Number(row.change),
    changePct: Number(row.change_pct),
    asOf: (row.as_of as Date).toISOString(),
    ranges: row.ranges,
    keyStats: row.key_stats,
    financials: row.financials,
    debtCoverage: row.debt_coverage,
    upcomingEarnings: row.upcoming_earnings,
    news: row.news,
  };
}

export async function readCompaniesJson(): Promise<{ status: number; body: string }> {
  const sql = getSql();
  const rows = await sql`SELECT * FROM companies ORDER BY ticker`;

  if (!rows.length) {
    return {
      status: 404,
      body: JSON.stringify({
        error: "No data yet — the daily refresh hasn't run. Trigger /api/refresh?secret=... once to seed it.",
      }),
    };
  }

  return { status: 200, body: JSON.stringify(rows.map(mapRow)) };
}
