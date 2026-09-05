// One-off schema setup. Run with:
//   node --env-file=.env.local scripts/migrate.mjs
import { neon } from "@neondatabase/serverless";

const sql = neon(process.env.DATABASE_URL);

await sql`
  CREATE TABLE IF NOT EXISTS companies (
    ticker TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    exchange TEXT NOT NULL,
    color TEXT NOT NULL,
    initial TEXT NOT NULL,
    last_price NUMERIC NOT NULL,
    change NUMERIC NOT NULL,
    change_pct NUMERIC NOT NULL,
    as_of TIMESTAMPTZ NOT NULL,
    ranges JSONB NOT NULL,
    key_stats JSONB NOT NULL,
    financials JSONB NOT NULL,
    debt_coverage JSONB NOT NULL,
    upcoming_earnings JSONB NOT NULL,
    news JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
  )
`;

console.log("companies table ready");
