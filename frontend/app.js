const RANGE_LABELS = {
  "1day": "1 day", "5days": "5 days", "1month": "1 month", "6months": "6 months",
  "ytd": "Year to date", "1year": "1 year", "5years": "5 years", "alltime": "All time",
};
const RANGE_ORDER = ["1day", "5days", "1month", "6months", "ytd", "1year", "5years", "alltime"];

let COMPANIES = [];
let current = null;
let chart, areaSeries;
let activeRange = "1day";

function fmtCompact(n) {
  if (n === null || n === undefined) return "—";
  const abs = Math.abs(n);
  if (abs >= 1e12) return (n / 1e12).toFixed(2) + "T";
  if (abs >= 1e9) return (n / 1e9).toFixed(2) + "B";
  if (abs >= 1e6) return (n / 1e6).toFixed(2) + "M";
  if (abs >= 1e3) return (n / 1e3).toFixed(2) + "K";
  return n.toFixed(2);
}
function fmtPct(n) {
  if (n === null || n === undefined) return "—";
  return (n * 100).toFixed(2) + "%";
}
function fmtSigned(n, suffix = "") {
  if (n === null || n === undefined) return "—";
  const sign = n >= 0 ? "+" : "";
  const abs = Math.abs(n);
  const body = abs >= 1000 ? n.toLocaleString(undefined, { maximumFractionDigits: 0 }) : n.toFixed(2);
  return `${sign}${body}${suffix}`;
}

let PREDICTIONS = {}; // `${ticker}_h${horizon}` -> prediction

async function loadData() {
  try {
    const res = await fetch("/api/dashboard-companies");
    if (!res.ok) throw new Error(`api/dashboard-companies ${res.status}`);
    COMPANIES = await res.json();
  } catch (e) {
    console.warn("Falling back to static snapshot:", e.message);
    const res = await fetch("public/data/companies.json");
    COMPANIES = await res.json();
  }
}

// Predictions are served by the AWS Lambda port of this endpoint (see
// deploy/aws-lambda/), not Vercel's own api/dashboard-predict.py -- the two
// run identical logic (deploy.sh stages the AWS image straight from
// api/_lib), this just moves where it executes.
const PREDICTIONS_URL = "https://wvw21pcxw6.execute-api.us-east-1.amazonaws.com/dashboard-predict";

async function loadPredictions() {
  try {
    const res = await fetch(PREDICTIONS_URL);
    if (!res.ok) throw new Error(`dashboard-predict ${res.status}`);
    const data = await res.json();
    PREDICTIONS = {};
    for (const p of data.predictions || []) {
      PREDICTIONS[`${p.ticker}_h${p.horizon}`] = p;
    }
  } catch (e) {
    console.warn("Predictions unavailable:", e.message);
    PREDICTIONS = {};
  }
}

function monogramHTML(c, size) {
  return `<span style="display:flex;align-items:center;justify-content:center;width:100%;height:100%;background:radial-gradient(circle at 30% 25%, ${c.color}dd, ${c.color}55 70%);font-size:${size}px;">${c.initial}</span>`;
}

window.__logoFallback = function (imgEl, ticker, size) {
  const c = COMPANIES.find((x) => x.ticker === ticker);
  if (!c || !imgEl.parentElement) return;
  imgEl.parentElement.innerHTML = monogramHTML(c, size);
};

function logoHTML(c, size) {
  const url = `public/logos/${c.ticker}.svg`;
  const pad = Math.round(size * 0.24);
  return `<img src="${url}" alt="${c.ticker} logo" style="width:100%;height:100%;object-fit:contain;box-sizing:border-box;padding:${pad}px;background:radial-gradient(circle at 30% 25%, ${c.color}dd, ${c.color}55 70%);" onerror="window.__logoFallback(this,'${c.ticker}',${size})" />`;
}

function populateSelector() {
  const menu = document.getElementById("switcherMenu");
  menu.innerHTML = COMPANIES.map((c) => {
    const up = c.changePct >= 0;
    return `<div class="switcher-item" data-ticker="${c.ticker}">
      <span class="mono-sm">${logoHTML(c, 11)}</span>
      <span>
        <span class="si-name">${c.name}</span><br/>
        <span class="si-ticker">${c.ticker}</span>
      </span>
      <span class="si-price">
        ${c.lastPrice.toFixed(2)}
        <span class="si-chg ${up ? "up" : "down"}" style="color:${up ? "var(--green)" : "var(--red)"}">${fmtSigned(c.changePct, "%")}</span>
      </span>
    </div>`;
  }).join("");

  menu.querySelectorAll(".switcher-item").forEach((el) => {
    el.addEventListener("click", () => {
      selectCompany(el.dataset.ticker);
      closeSwitcher();
    });
  });

  const switcherEl = document.getElementById("switcher");
  const btn = document.getElementById("switcherBtn");
  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    switcherEl.classList.toggle("open");
  });
  document.addEventListener("click", () => closeSwitcher());
}

function closeSwitcher() {
  document.getElementById("switcher").classList.remove("open");
}

function selectCompany(ticker) {
  current = COMPANIES.find((c) => c.ticker === ticker) || COMPANIES[0];
  document.querySelectorAll(".switcher-item").forEach((el) => {
    el.classList.toggle("selected", el.dataset.ticker === current.ticker);
  });
  renderHeader();
  renderRangeTabs();
  renderChart(activeRange in current.ranges ? activeRange : RANGE_ORDER.find(r => current.ranges[r]));
  renderKeyStats();
  renderEarnings();
  renderFinancials();
  renderNews();
  renderPredictions();

  document.querySelector(".wrap").classList.remove("fade-in");
  void document.querySelector(".wrap").offsetWidth;
  document.querySelector(".wrap").classList.add("fade-in");
}

function animatePrice(el, from, to, decimals = 2, duration = 500) {
  const start = performance.now();
  function tick(now) {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    const val = from + (to - from) * eased;
    el.textContent = val.toFixed(decimals);
    if (t < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

function renderHeader() {
  const logoEl = document.getElementById("companyLogo");
  logoEl.innerHTML = logoHTML(current, 26);
  logoEl.style.setProperty("--mono-glow", current.color + "80");

  document.getElementById("companyName").textContent = current.name;
  document.getElementById("switcherMono").innerHTML = logoHTML(current, 10);
  document.getElementById("switcherLabel").textContent = `${current.ticker} — ${current.name}`;
  document.getElementById("exchangeLabel").textContent = `${current.ticker} · ${current.exchange}`;
  document.getElementById("chartTitle").textContent = `${current.ticker} chart`;
  document.getElementById("earningsTitle").textContent = `${current.ticker} upcoming earnings`;
  document.getElementById("keyStatsTitle").textContent = `Key stats`;
  document.getElementById("newsTitle").textContent = `${current.ticker} news`;

  const up = current.changePct >= 0;
  const priceEl = document.getElementById("priceMain");
  const from = parseFloat(priceEl.textContent) || current.lastPrice;
  animatePrice(priceEl, from, current.lastPrice);

  const deltaEl = document.getElementById("priceDelta");
  deltaEl.className = "delta " + (up ? "up" : "down");
  deltaEl.textContent = `${fmtSigned(current.change)} ${fmtSigned(current.changePct, "%")}`;
  document.getElementById("priceAsOf").textContent =
    `Last update ${new Date(current.asOf).toLocaleString()}`;
}

function renderRangeTabs() {
  const wrap = document.getElementById("rangeTabs");
  wrap.innerHTML = "";
  RANGE_ORDER.forEach((key) => {
    const r = current.ranges[key];
    if (!r) return;
    const btn = document.createElement("button");
    btn.className = key === activeRange ? "active" : "";
    const up = r.changePct >= 0;
    btn.innerHTML = `<span class="rlabel">${RANGE_LABELS[key]}</span><span class="rchange ${up ? "up" : "down"}">${fmtSigned(r.changePct, "%")}</span>`;
    btn.addEventListener("click", () => {
      activeRange = key;
      renderRangeTabs();
      renderChart(key);
    });
    wrap.appendChild(btn);
  });
}

function drawAreaChart(containerId, rangeKey, height, readoutIds) {
  const range = current.ranges[rangeKey];
  if (!range) return null;

  const container = document.getElementById(containerId);
  container.innerHTML = "";

  const isUp = range.changePct >= 0;
  const lineColor = isUp ? "#22c55e" : "#ef4444";
  const topColor = isUp ? "rgba(34,197,94,0.28)" : "rgba(239,68,68,0.28)";
  const bottomColor = isUp ? "rgba(34,197,94,0.02)" : "rgba(239,68,68,0.02)";

  const c = LightweightCharts.createChart(container, {
    width: container.clientWidth,
    height,
    layout: { background: { color: "transparent" }, textColor: "#8a8a8a", fontSize: 11 },
    grid: { vertLines: { visible: false }, horzLines: { color: "#161616" } },
    rightPriceScale: { borderColor: "#232323" },
    timeScale: { borderColor: "#232323", timeVisible: rangeKey === "1day" || rangeKey === "5days" },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
  });

  const series = c.addAreaSeries({ lineColor, topColor, bottomColor, lineWidth: 2 });

  const seen = new Set();
  const data = range.points
    .map(([ts, v]) => ({ time: Math.floor(ts / 1000), value: v }))
    .filter((p) => {
      if (seen.has(p.time)) return false;
      seen.add(p.time);
      return true;
    })
    .sort((a, b) => a.time - b.time);

  series.setData(data);
  c.timeScale().fitContent();

  if (readoutIds) {
    const readout = document.getElementById(readoutIds.readout);
    const crPrice = document.getElementById(readoutIds.price);
    const crTime = document.getElementById(readoutIds.time);
    const showTime = rangeKey === "1day" || rangeKey === "5days";
    c.subscribeCrosshairMove((param) => {
      if (!param.time || !param.point) {
        readout.classList.remove("visible");
        return;
      }
      const point = param.seriesData.get(series);
      if (!point) {
        readout.classList.remove("visible");
        return;
      }
      const dt = new Date(param.time * 1000);
      crPrice.textContent = `$${point.value.toFixed(2)}`;
      crPrice.style.color = lineColor;
      crTime.textContent = showTime
        ? dt.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
        : dt.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
      readout.classList.add("visible");
    });
  }

  new ResizeObserver(() => {
    c.applyOptions({ width: container.clientWidth });
  }).observe(container);

  return c;
}

function renderChart(rangeKey) {
  activeRange = rangeKey;
  chart = drawAreaChart("priceChart", rangeKey, 340, { readout: "crosshairReadout", price: "crPrice", time: "crTime" });

  const modal = document.getElementById("chartModal");
  if (modal.classList.contains("open")) renderChartFull(rangeKey);
}

function renderChartFull(rangeKey) {
  drawAreaChart("priceChartFull", rangeKey, 520, null);
}

function openChartModal() {
  document.getElementById("chartModal").classList.add("open");
  document.getElementById("chartModalTitle").textContent = `${current.ticker} chart`;
  renderRangeTabsFull();
  renderChartFull(activeRange);
}

function closeChartModal() {
  document.getElementById("chartModal").classList.remove("open");
}

function renderRangeTabsFull() {
  const wrap = document.getElementById("rangeTabsFull");
  wrap.innerHTML = "";
  RANGE_ORDER.forEach((key) => {
    const r = current.ranges[key];
    if (!r) return;
    const btn = document.createElement("button");
    btn.className = key === activeRange ? "active" : "";
    const up = r.changePct >= 0;
    btn.innerHTML = `<span class="rlabel">${RANGE_LABELS[key]}</span><span class="rchange ${up ? "up" : "down"}">${fmtSigned(r.changePct, "%")}</span>`;
    btn.addEventListener("click", () => {
      activeRange = key;
      renderRangeTabs();
      renderRangeTabsFull();
      renderChartFull(key);
      chart = drawAreaChart("priceChart", key, 340, { readout: "crosshairReadout", price: "crPrice", time: "crTime" });
    });
    wrap.appendChild(btn);
  });
}

function renderEarnings() {
  const e = current.upcomingEarnings;
  const grid = document.getElementById("earningsGrid");
  if (!e || !e.nextReportDate) {
    grid.innerHTML = [
      ["Next report date", "—"],
      ["Report period", "—"],
      ["EPS estimate", "—"],
      ["Revenue estimate", "—"],
    ]
      .map(([label, val]) => `<div><div class="stat-label">${label}</div><div class="stat-value">${val}</div></div>`)
      .join("");
    return;
  }
  const dateLabel = new Date(e.nextReportDate).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  const rows = [
    ["Next report date", (e.isEstimate ? "≈ " : "") + dateLabel],
    ["Report period", e.reportPeriod || "—"],
    ["EPS estimate", e.epsEstimate != null ? e.epsEstimate.toFixed(2) + " usd" : "—"],
    ["Revenue estimate", fmtCompact(e.revenueEstimate)],
  ];
  grid.innerHTML = rows
    .map(([label, val]) => `<div><div class="stat-label">${label}</div><div class="stat-value">${val}</div></div>`)
    .join("");
}

function renderKeyStats() {
  const s = current.keyStats;
  const grid = document.getElementById("keyStatsGrid");
  const rows = [
    ["Market capitalization", fmtCompact(s.marketCap)],
    ["Dividend yield (indicated)", s.dividendYield ? s.dividendYield.toFixed(2) + "%" : "—"],
    ["Price to earnings ratio (TTM)", s.peRatioTTM ? s.peRatioTTM.toFixed(2) : "—"],
    ["Basic EPS (TTM)", s.epsTTM ? s.epsTTM.toFixed(2) + " usd" : "—"],
    ["Revenue (FY)", fmtCompact(s.revenueFY)],
    ["Shares float", fmtCompact(s.sharesFloat)],
    ["Beta (1Y)", s.beta ? s.beta.toFixed(2) : "—"],
  ];
  grid.innerHTML = rows
    .map(([label, val]) => `<div><div class="stat-label">${label}</div><div class="stat-value">${val}</div></div>`)
    .join("");
}

function barChart(containerId, labels, series) {
  const el = document.getElementById(containerId);
  el.innerHTML = "";
  const w = el.clientWidth, h = 190;
  const padL = 10, padR = 10, padTop = 10, padBottom = 22;
  const plotW = w - padL - padR, plotH = h - padTop - padBottom;

  const allVals = series.flatMap((s) => s.values.filter((v) => v !== null && v !== undefined));
  // Real financial data can be negative (e.g. a quarter with negative free cash flow) --
  // those must render below a zero line, not as an equal-height bar like a positive value.
  const maxPos = Math.max(0, ...allVals.filter((v) => v >= 0));
  const maxNeg = Math.max(0, ...allVals.filter((v) => v < 0).map((v) => -v));
  const hasNegative = maxNeg > 0;
  const totalRange = maxPos + maxNeg || 1;
  const baselineY = hasNegative ? padTop + plotH * (maxPos / totalRange) : padTop + plotH;
  const posScale = maxPos > 0 ? (baselineY - padTop) / maxPos : 0;
  const negScale = maxNeg > 0 ? (padTop + plotH - baselineY) / maxNeg : 0;

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", w);
  svg.setAttribute("height", h);
  svg.style.display = "block";

  if (hasNegative) {
    const zeroLine = document.createElementNS("http://www.w3.org/2000/svg", "line");
    zeroLine.setAttribute("x1", padL);
    zeroLine.setAttribute("x2", padL + plotW);
    zeroLine.setAttribute("y1", baselineY);
    zeroLine.setAttribute("y2", baselineY);
    zeroLine.setAttribute("stroke", "#333");
    zeroLine.setAttribute("stroke-width", "1");
    svg.appendChild(zeroLine);
  }

  const n = labels.length;
  const groupW = plotW / n;
  const barGap = 3;
  const barW = Math.max(4, (groupW - barGap * (series.length + 1)) / series.length);

  labels.forEach((label, i) => {
    const groupX = padL + i * groupW;
    series.forEach((s, si) => {
      const val = s.values[i];
      if (val === null || val === undefined) return;
      const isNeg = val < 0;
      const bh = isNeg ? -val * negScale : val * posScale;
      const x = groupX + barGap + si * (barW + barGap);
      const y = isNeg ? baselineY : baselineY - bh;
      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.setAttribute("x", x);
      rect.setAttribute("y", y);
      rect.setAttribute("width", barW);
      rect.setAttribute("height", Math.max(1, bh));
      rect.setAttribute("fill", s.color);
      rect.setAttribute("rx", 2);
      if (isNeg) rect.setAttribute("opacity", "0.55");
      svg.appendChild(rect);
    });
    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", groupX + groupW / 2);
    text.setAttribute("y", h - 6);
    text.setAttribute("text-anchor", "middle");
    text.setAttribute("fill", "#5c5c5c");
    text.setAttribute("font-size", "10");
    text.textContent = label;
    svg.appendChild(text);
  });

  el.appendChild(svg);
}

function setTogglePeriod(toggleEl, period) {
  toggleEl.dataset.period = period;
  toggleEl.querySelectorAll("span[data-val]").forEach((el) => {
    el.classList.toggle("active", el.dataset.val === period);
  });
}

function initFinancialsToggles() {
  [document.getElementById("perfToggle"), document.getElementById("debtToggle")].forEach((toggleEl) => {
    toggleEl.querySelectorAll("span[data-val]").forEach((el) => {
      el.addEventListener("click", () => {
        setTogglePeriod(toggleEl, el.dataset.val);
        renderFinancials();
      });
    });
  });
}

function renderFinancials() {
  const perfPeriod = document.getElementById("perfToggle").dataset.period;
  const debtPeriod = document.getElementById("debtToggle").dataset.period;

  const fin = current.financials && current.financials[perfPeriod];
  if (!fin || !fin.labels || !fin.labels.length) {
    document.getElementById("perfChart").innerHTML =
      `<div style="color:#5c5c5c;font-size:12px;padding-top:70px;text-align:center;">No ${perfPeriod} financial data available</div>`;
  } else {
    const scaleFactor = Math.max(1, ...fin.revenue.filter(Boolean)) || 1;
    const marginScaled = fin.netMarginPct.map((m) => (m === null ? null : (m / 100) * scaleFactor * 0.6));
    barChart("perfChart", fin.labels, [
      { values: fin.revenue, color: "#3b82f6" },
      { values: fin.netIncome, color: "#22d3c9" },
      { values: marginScaled, color: "#f5b942" },
    ]);
  }

  const dc = current.debtCoverage && current.debtCoverage[debtPeriod];
  if (dc && dc.labels && dc.labels.length) {
    barChart("debtChart", dc.labels, [
      { values: dc.debt, color: "#ec4899" },
      { values: dc.freeCashFlow, color: "#60a5fa" },
      { values: dc.cash, color: "#a78bfa" },
    ]);
  } else {
    document.getElementById("debtChart").innerHTML =
      `<div style="color:#5c5c5c;font-size:12px;padding-top:70px;text-align:center;">No ${debtPeriod} balance sheet data available</div>`;
  }
}

function renderNews() {
  const list = document.getElementById("newsList");
  const items = current.news || [];
  list.innerHTML = "";
  for (let i = 0; i < items.length; i += 2) {
    const row = document.createElement("div");
    row.className = "news-row";
    [items[i], items[i + 1]].forEach((item) => {
      if (!item) {
        row.appendChild(document.createElement("div"));
        return;
      }
      const div = document.createElement("div");
      div.className = "news-item";
      div.innerHTML = `<div class="meta">${item.publisher || "News"}</div><div class="headline">${item.title}</div>`;
      row.appendChild(div);
    });
    list.appendChild(row);
  }
  if (!items.length) {
    list.innerHTML = '<div style="color:#5c5c5c;font-size:12px;">No recent headlines available.</div>';
  }
}

const MODEL_LABELS = {
  naive: "naive baseline",
  logistic_regression: "logistic regression",
  random_forest: "random forest",
  xgboost: "XGBoost",
  lightgbm: "LightGBM",
};

// Real predictions from trained model artifacts, served by /api/predict.
// Walk-forward CV accuracy (historical, out-of-sample) is shown alongside the
// per-call confidence so a naive baseline's deterministic "100%" doesn't read
// as more trustworthy than it is.
function renderPredictions() {
  const row = document.getElementById("predictRow");
  const horizons = [
    { key: "1-day", h: 1 },
    { key: "5-day", h: 5 },
    { key: "30-day", h: 30 },
  ];

  row.innerHTML = horizons
    .map(({ key, h }) => {
      const p = PREDICTIONS[`${current.ticker}_h${h}`];
      if (!p) {
        return `<div class="predict-pill">
          <div class="h">${key} horizon</div>
          <div class="dir" style="color:var(--text-faint)">No model yet</div>
        </div>`;
      }
      const up = p.direction === "up";
      const barColor = up ? "var(--green)" : "var(--red)";
      const modelLabel = MODEL_LABELS[p.model] || p.model;
      const cvAcc = p.cvAccuracy != null ? (p.cvAccuracy * 100).toFixed(1) + "%" : "—";

      const ex = p.explanation;
      let whyHtml = "";
      if (ex && ex.top && ex.top.length) {
        const chips = ex.top
          .slice(0, 2)
          .map((t) => {
            const cls = t.direction === "up" ? "up" : t.direction === "down" ? "down" : "neutral";
            const arrow = t.direction === "up" ? "▲" : t.direction === "down" ? "▼" : "•";
            return `<span class="why-chip ${cls}">${arrow} ${t.label}</span>`;
          })
          .join("");
        whyHtml = `<div class="why" title="${ex.note}">${chips}</div>`;
      }

      return `<div class="predict-pill">
        <div class="h">${key} horizon</div>
        <div class="dir ${up ? "up" : "down"}">${up ? "▲ UP" : "▼ DOWN"}</div>
        <div class="prob-bar"><div class="fill" style="width:0%;background:${barColor}" data-target="${(p.confidence * 100).toFixed(1)}"></div></div>
        <div class="conf">${(p.confidence * 100).toFixed(1)}% confidence · via ${modelLabel}</div>
        <div class="conf" style="margin-top:2px;">${cvAcc} walk-forward CV accuracy</div>
        ${whyHtml}
      </div>`;
    })
    .join("");

  requestAnimationFrame(() => {
    row.querySelectorAll(".fill").forEach((el) => {
      el.style.width = el.dataset.target + "%";
    });
  });
}

function initChartToolbar() {
  document.getElementById("expandBtn").addEventListener("click", openChartModal);
  document.getElementById("fullChartBtn").addEventListener("click", openChartModal);
  document.getElementById("chartModalClose").addEventListener("click", closeChartModal);
  document.getElementById("chartModal").addEventListener("click", (e) => {
    if (e.target.id === "chartModal") closeChartModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeChartModal();
  });
  document.getElementById("shareBtn").addEventListener("click", async () => {
    const url = `${location.origin}${location.pathname}#${current.ticker}`;
    try {
      await navigator.clipboard.writeText(url);
      const btn = document.getElementById("shareBtn");
      const original = btn.textContent;
      btn.textContent = "✓";
      setTimeout(() => (btn.textContent = original), 1200);
    } catch (e) {
      console.warn("Clipboard write failed:", e.message);
    }
  });
}

(async function init() {
  document.getElementById("companyName").classList.add("skel");
  document.getElementById("priceMain").classList.add("skel");
  await loadData();
  document.getElementById("companyName").classList.remove("skel");
  document.getElementById("priceMain").classList.remove("skel");
  populateSelector();
  initFinancialsToggles();
  initChartToolbar();
  selectCompany(location.hash ? location.hash.slice(1).toUpperCase() : "AMZN");

  // Predictions load separately (can be slower on a cold cache) and
  // re-render once ready without blocking the rest of the dashboard.
  await loadPredictions();
  renderPredictions();
})();
