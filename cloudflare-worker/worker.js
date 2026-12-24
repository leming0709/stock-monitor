// 智信号 · Cloudflare Worker 免费全市场行情与搜索代理
// 部署方式：登录 dash.cloudflare.com -> Workers & Pages -> Create Worker -> 粘贴本代码 -> Deploy

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Content-Type": "application/json; charset=utf-8",
};

const FETCH_HEADERS = {
  "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
  "Accept": "application/json",
};

function jsonResp(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: CORS_HEADERS });
}

function mapCurrency(code, symbol) {
  const c = (code || "").toUpperCase();
  if (c === "CNY" || c === "RMB" || symbol.endsWith(".SS") || symbol.endsWith(".SZ")) return "¥";
  if (c === "HKD" || symbol.endsWith(".HK")) return "HK$";
  if (c === "JPY" || symbol.endsWith(".T")) return "JP¥";
  if (c === "KRW" || symbol.endsWith(".KS") || symbol.endsWith(".KQ")) return "₩";
  return "$";
}

async function fetchYahooJson(pathAndQuery) {
  const hosts = ["https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com"];
  let lastErr = "upstream failed";
  for (const host of hosts) {
    try {
      const r = await fetch(host + pathAndQuery, { headers: FETCH_HEADERS });
      if (r.ok) return await r.json();
      lastErr = `HTTP ${r.status}`;
    } catch (e) {
      lastErr = String(e);
    }
  }
  throw new Error(lastErr);
}

export default {
  async fetch(request) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";

    if (path === "/" || path === "/ping") {
      return jsonResp({ ok: true, service: "zhixinhao-proxy", ts: Date.now() });
    }

    if (path === "/search") {
      const q = (url.searchParams.get("q") || "").trim();
      if (!q) return jsonResp({ quotes: [] });
      try {
        const raw = await fetchYahooJson(`/v1/finance/search?q=${encodeURIComponent(q)}&quotesCount=12&newsCount=0&listsCount=0`);
        const allowed = new Set(["EQUITY", "ETF", "INDEX", "MUTUALFUND"]);
        const quotes = (raw.quotes || [])
          .filter(item => item.symbol && allowed.has((item.quoteType || "").toUpperCase()))
          .slice(0, 10)
          .map(item => ({
            symbol: item.symbol,
            name: item.shortname || item.longname || item.symbol,
            exchange: item.exchDisp || item.exchange || "",
            quoteType: item.quoteType || "EQUITY",
            sector: item.sectorDisp || item.industryDisp || item.exchDisp || "全球市场",
          }));
        return jsonResp({ quotes });
      } catch (e) {
        return jsonResp({ error: String(e), quotes: [] }, 502);
      }
    }

    if (path === "/quote") {
      const sym = (url.searchParams.get("symbol") || "").trim();
      if (!sym) return jsonResp({ error: "missing symbol" }, 400);
      try {
        const raw = await fetchYahooJson(`/v8/finance/chart/${encodeURIComponent(sym)}?range=1y&interval=1d`);
        const res = raw?.chart?.result?.[0];
        if (!res) return jsonResp({ error: "symbol not found" }, 404);
        const meta = res.meta || {};
        const quote = res.indicators?.quote?.[0] || {};
        const rawCloses = quote.close || [];
        const rawVols = quote.volume || [];
        const closes = rawCloses.filter(v => typeof v === "number" && !Number.isNaN(v)).map(v => +v.toFixed(2));
        if (closes.length === 0) return jsonResp({ error: "no price history" }, 404);

        const price = typeof meta.regularMarketPrice === "number" ? +meta.regularMarketPrice.toFixed(2) : closes[closes.length - 1];
        const prevClose = typeof meta.previousClose === "number"
          ? +meta.previousClose.toFixed(2)
          : (closes.length >= 2 ? closes[closes.length - 2] : price);

        const hist30 = closes.slice(-30);
        const ma60Slice = closes.slice(-60);
        const ma200Slice = closes.slice(-200);
        const ma60 = +(ma60Slice.reduce((a, b) => a + b, 0) / ma60Slice.length).toFixed(2);
        const ma200 = +(ma200Slice.reduce((a, b) => a + b, 0) / ma200Slice.length).toFixed(2);
        const low52 = typeof meta.fiftyTwoWeekLow === "number" ? +meta.fiftyTwoWeekLow.toFixed(2) : +Math.min(...closes).toFixed(2);
        const high52 = typeof meta.fiftyTwoWeekHigh === "number" ? +meta.fiftyTwoWeekHigh.toFixed(2) : +Math.max(...closes).toFixed(2);

        let volRatio = null;
        const vols = rawVols.filter(v => typeof v === "number" && v > 0);
        if (vols.length >= 6) {
          const prior = vols.length >= 21 ? vols.slice(-21, -1) : vols.slice(0, -1);
          const avgV = prior.reduce((a, b) => a + b, 0) / prior.length;
          if (avgV > 0) volRatio = +(vols[vols.length - 1] / avgV).toFixed(2);
        }

        return jsonResp({
          symbol: meta.symbol || sym,
          name: meta.shortName || meta.longName || sym,
          currency: mapCurrency(meta.currency, sym),
          price,
          prevClose,
          history: hist30,
          ma60,
          ma200,
          low52,
          high52,
          volRatio,
          pe: null,
        });
      } catch (e) {
        return jsonResp({ error: String(e) }, 502);
      }
    }

    return jsonResp({ error: "not found" }, 404);
  },
};
