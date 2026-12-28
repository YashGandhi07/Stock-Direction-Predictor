import { neon, type NeonQueryFunction } from "@neondatabase/serverless";

// Lazy singleton: neon() throws if DATABASE_URL is unset, which would crash
// module load (and therefore the build) if this ran at import time.
let _sql: NeonQueryFunction<false, false> | null = null;

export function getSql() {
  if (!_sql) {
    _sql = neon(process.env.DATABASE_URL!);
  }
  return _sql;
}
