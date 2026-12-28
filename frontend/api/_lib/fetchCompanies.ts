import YahooFinance from "yahoo-finance2";

const yf = new YahooFinance({ suppressNotices: ["yahooSurvey"] });

export const COMPANIES = [
  { ticker: "AMZN", name: "Amazon.com, Inc.", domain: "amazon.com", exchange: "Nasdaq Stock Market", color: "#ff9900", initial: "a" },
  { ticker: "AAPL", name: "Apple Inc.", domain: "apple.com", exchange: "Nasdaq Stock Market", color: "#a3aaae", initial: "" },
  { ticker: "MSFT", name: "Microsoft Corporation", domain: "microsoft.com", exchange: "Nasdaq Stock Market", color: "#00a4ef", initial: "M" },
  { ticker: "GOOGL", name: "Alphabet Inc.", domain: "abc.xyz", exchange: "Nasdaq Stock Market", color: "#4285f4", initial: "G" },
  { ticker: "NVDA", name: "NVIDIA Corporation", domain: "nvidia.com", exchange: "Nasdaq Stock Market", color: "#76b900", initial: "N" },
  { ticker: "TSLA", name: "Tesla, Inc.", domain: "tesla.com", exchange: "Nasdaq Stock Market", color: "#e82127", initial: "T" },
  { ticker: "META", name: "Meta Platforms, Inc.", domain: "meta.com", exchange: "Nasdaq Stock Market", color: "#0866ff", initial: "∞" },
] as const;

type RangeKey = "1day" | "5days" | "1month" | "6months" | "ytd" | "1year" | "5years" | "alltime";

const RANGE_SPECS: Record<RangeKey, { period1: () => Date; interval: "5m" | "15m" | "1d" | "1wk" | "1mo" }> = {
  // Reaches back over a long weekend; only the latest session is kept below.
  "1day": { period1: () => daysAgo(5), interval: "5m" },
  "5days": { period1: () => daysAgo(5), interval: "15m" },
  "1month": { period1: () => monthsAgo(1), interval: "1d" },
  "6months": { period1: () => monthsAgo(6), interval: "1d" },
  ytd: { period1: () => startOfYear(), interval: "1d" },
  "1year": { period1: () => yearsAgo(1), interval: "1d" },
  "5years": { period1: () => yearsAgo(5), interval: "1wk" },
  alltime: { period1: () => new Date("1990-01-01"), interval: "1mo" },
};
const RANGE_ORDER: RangeKey[] = ["1day", "5days", "1month", "6months", "ytd", "1year", "5years", "alltime"];

function daysAgo(n: number): Date {
  return new Date(Date.now() - n * 24 * 3600 * 1000);
}
function monthsAgo(n: number): Date {
  const d = new Date();
  d.setMonth(d.getMonth() - n);
  return d;
}
function yearsAgo(n: number): Date {
  const d = new Date();
  d.setFullYear(d.getFullYear() - n);
  return d;
}
function startOfYear(): Date {
  const d = new Date();
  return new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
}
function utcDateKey(d: Date): string {
  return d.toISOString().slice(0, 10);
}
function pctChange(first: number, last: number): number {
  if (!first) return 0;
  return Math.round(((last / first - 1) * 100) * 100) / 100;
}

async function buildCompany(spec: (typeof COMPANIES)[number]) {
  const { ticker } = spec;

  const [quote, summary] = await Promise.all([
    yf.quote(ticker),
    yf.quoteSummary(ticker, {
      modules: [
        "summaryDetail",
        "defaultKeyStatistics",
        "financialData",
        "incomeStatementHistoryQuarterly",
        "calendarEvents",
        "earningsTrend",
      ],
    }),
  ]);

  const lastPrice = quote.regularMarketPrice ?? 0;
  const prevClose = quote.regularMarketPreviousClose ?? lastPrice;
  const change = quote.regularMarketChange ?? lastPrice - prevClose;
  const changePct = quote.regularMarketChangePercent ?? pctChange(prevClose, lastPrice);

  const ranges: Record<string, { points: [number, number][]; changePct: number }> = {};
  for (const key of RANGE_ORDER) {
    try {
      const { period1, interval } = RANGE_SPECS[key];
      const chart = await yf.chart(ticker, { period1: period1(), interval });
      let quotes = chart.quotes.filter((q) => q.close != null);
      if (!quotes.length) continue;

      if (key === "1day") {
        const lastDay = utcDateKey(quotes[quotes.length - 1].date);
        quotes = quotes.filter((q) => utcDateKey(q.date) === lastDay);
      }

      const points: [number, number][] = quotes.map((q) => [q.date.getTime(), Math.round((q.close as number) * 10000) / 10000]);
      const rangeChangePct =
        key === "1day"
          ? pctChange(prevClose, points[points.length - 1][1])
          : pctChange(points[0][1], points[points.length - 1][1]);

      ranges[key] = { points, changePct: rangeChangePct };
    } catch (e) {
      console.error(`range ${key} failed for ${ticker}`, (e as Error).message);
    }
  }

  function quarterLabel(d: Date): string {
    const quarter = Math.floor(d.getUTCMonth() / 3) + 1;
    return `Q${quarter} '${String(d.getUTCFullYear()).slice(2)}`;
  }
  function yearLabel(d: Date): string {
    return `FY ${d.getUTCFullYear()}`;
  }

  // Quarterly income statement: incomeStatementHistoryQuarterly, despite being the
  // deprecated endpoint, has the CURRENT quarter populated where fundamentalsTimeSeries
  // lags a quarter behind (verified against SEC EDGAR filings -- both are accurate where
  // populated, but only this one has the latest quarter). Annual has no such alternative.
  function quarterlyFinancialsFromHistory() {
    const history = summary.incomeStatementHistoryQuarterly?.incomeStatementHistory ?? [];
    const quarters = [...history].slice(0, 4).reverse();
    const labels = quarters.map((q) => quarterLabel(new Date(q.endDate as unknown as string)));
    const revenue = quarters.map((q) => (q.totalRevenue != null ? Number(q.totalRevenue) : null));
    const netIncome = quarters.map((q) => (q.netIncome != null ? Number(q.netIncome) : null));
    const netMarginPct = revenue.map((rev, i) => (rev ? Math.round(((netIncome[i] ?? 0) / rev) * 1000) / 10 : null));
    return labels.length ? { labels, revenue, netIncome, netMarginPct } : null;
  }

  async function fetchFinancials(type: "quarterly" | "annual") {
    if (type === "quarterly") return quarterlyFinancialsFromHistory();
    const period1 = new Date(Date.now() - 5 * 365 * 24 * 3600 * 1000);
    const period2 = new Date();
    const rows = await yf.fundamentalsTimeSeries(ticker, { period1, period2, type, module: "financials" });
    const recent = rows.filter((q) => q.TYPE === "FINANCIALS").slice(-4);
    const labels = recent.map((q) => yearLabel(new Date(q.date)));
    const revenue = recent.map((q) => (q.totalRevenue != null ? Number(q.totalRevenue) : null));
    const netIncome = recent.map((q) => (q.netIncome != null ? Number(q.netIncome) : null));
    const netMarginPct = revenue.map((rev, i) => (rev ? Math.round(((netIncome[i] ?? 0) / rev) * 1000) / 10 : null));
    return labels.length ? { labels, revenue, netIncome, netMarginPct } : null;
  }

  async function fetchDebtCoverage(type: "quarterly" | "annual") {
    const period1 = new Date(Date.now() - (type === "annual" ? 5 * 365 : 550) * 24 * 3600 * 1000);
    const period2 = new Date();
    const [balanceSheet, cashFlow] = await Promise.all([
      yf.fundamentalsTimeSeries(ticker, { period1, period2, type, module: "balance-sheet" }),
      yf.fundamentalsTimeSeries(ticker, { period1, period2, type, module: "cash-flow" }),
    ]);
    const recent = balanceSheet.filter((q) => q.TYPE === "BALANCE_SHEET").slice(-4);
    const cfByDate = new Map(cashFlow.filter((q) => q.TYPE === "CASH_FLOW").map((q) => [new Date(q.date).toISOString().slice(0, 10), q]));
    const labelFn = type === "annual" ? yearLabel : quarterLabel;
    const labels = recent.map((q) => labelFn(new Date(q.date)));
    const debt = recent.map((q) => (q.totalDebt != null ? Number(q.totalDebt) : null));
    const cash = recent.map((q) => (q.cashAndCashEquivalents != null ? Number(q.cashAndCashEquivalents) : null));
    const fcf = recent.map((q) => {
      const cf = cfByDate.get(new Date(q.date).toISOString().slice(0, 10));
      return cf?.freeCashFlow != null ? Number(cf.freeCashFlow) : null;
    });
    return labels.length ? { labels, debt, freeCashFlow: fcf, cash } : null;
  }

  let financials: Record<string, unknown> = {};
  try {
    const [quarterly, annual] = await Promise.all([fetchFinancials("quarterly"), fetchFinancials("annual")]);
    financials = { quarterly, annual };
  } catch (e) {
    console.error(`financials failed for ${ticker}`, (e as Error).message);
  }

  let debtCoverage: Record<string, unknown> = {};
  try {
    const [quarterly, annual] = await Promise.all([fetchDebtCoverage("quarterly"), fetchDebtCoverage("annual")]);
    debtCoverage = { quarterly, annual };
  } catch (e) {
    console.error(`debt/coverage failed for ${ticker}`, (e as Error).message);
  }

  let upcomingEarnings: Record<string, unknown> = {};
  try {
    const earnings = summary.calendarEvents?.earnings;
    const trend = summary.earningsTrend?.trend?.find((t) => t.period === "0q") ?? summary.earningsTrend?.trend?.[0];
    const nextDate = earnings?.earningsDate?.[0] ?? null;
    let reportPeriod: string | null = null;
    if (trend?.endDate) {
      const d = new Date(trend.endDate as unknown as string);
      const quarter = Math.floor(d.getUTCMonth() / 3) + 1;
      reportPeriod = `Q${quarter} ${d.getUTCFullYear()}`;
    }
    upcomingEarnings = {
      nextReportDate: nextDate ? new Date(nextDate as unknown as string).toISOString() : null,
      isEstimate: earnings?.isEarningsDateEstimate ?? true,
      reportPeriod,
      epsEstimate: earnings?.earningsAverage ?? trend?.earningsEstimate?.avg ?? null,
      revenueEstimate: earnings?.revenueAverage ?? trend?.revenueEstimate?.avg ?? null,
    };
  } catch (e) {
    console.error(`earnings failed for ${ticker}`, (e as Error).message);
  }

  let news: { title: string; publisher: string }[] = [];
  try {
    const results = await yf.search(ticker, { newsCount: 6 });
    news = (results.news ?? []).slice(0, 6).map((n) => ({ title: n.title, publisher: n.publisher }));
  } catch (e) {
    console.error(`news failed for ${ticker}`, (e as Error).message);
  }

  return {
    ticker,
    name: spec.name,
    domain: spec.domain,
    exchange: spec.exchange,
    color: spec.color,
    initial: spec.initial,
    lastPrice: Math.round(lastPrice * 100) / 100,
    change: Math.round(change * 100) / 100,
    changePct: Math.round(changePct * 100) / 100,
    asOf: new Date().toISOString(),
    ranges,
    keyStats: {
      marketCap: quote.marketCap ?? null,
      dividendYield: quote.dividendYield ?? null,
      peRatioTTM: quote.trailingPE ?? null,
      epsTTM: quote.epsTrailingTwelveMonths ?? null,
      revenueFY: summary.financialData?.totalRevenue ?? null,
      sharesFloat: summary.defaultKeyStatistics?.floatShares ?? null,
      beta: summary.defaultKeyStatistics?.beta ?? summary.summaryDetail?.beta ?? null,
    },
    financials,
    debtCoverage,
    upcomingEarnings,
    news,
  };
}

export async function fetchAllCompanies() {
  // Each company involves ~11 sequential Yahoo Finance calls (quote, quoteSummary,
  // 8 chart ranges, news). Fetching all 7 companies one at a time easily exceeds a
  // minute and blows past the function's time limit, so fan out across companies
  // and only serialize the network calls within a single company.
  const settled = await Promise.allSettled(COMPANIES.map((spec) => buildCompany(spec)));
  const results = [];
  for (let i = 0; i < settled.length; i++) {
    const outcome = settled[i];
    if (outcome.status === "fulfilled") {
      results.push(outcome.value);
    } else {
      console.error(`FAILED ${COMPANIES[i].ticker}`, (outcome.reason as Error).message);
    }
  }
  return results;
}
