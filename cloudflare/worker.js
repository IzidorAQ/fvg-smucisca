// Cloudflare Worker: posrednik za PromoTurismoFVG Infoneve.
// turismofvg.it ne dovoli branja z drugih strani (CORS) in blokira GitHub Actions,
// zato aplikacija stran prebere prek tega posrednika.
//
// Varnost: posreduje SAMO stran /montagna/infoneve z dovoljenimi parametri,
// odgovor pa sme brati samo aplikacija na ALLOWED_ORIGIN.
//
// Uporaba: https://<ime>.<racun>.workers.dev/?hub=tarvisio&day=today&type=1

const ALLOWED_ORIGIN = "https://izidoraq.github.io";
const TARGET = "https://www.turismofvg.it/montagna/infoneve";
const ALLOWED_PARAMS = ["hub", "day", "type"];
const CACHE_SECONDS = 600; // 10 minut

function corsHeaders() {
  return {
    "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Vary": "Origin",
  };
}

export default {
  async fetch(request) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders() });
    }
    if (request.method !== "GET") {
      return new Response("Dovoljen je samo GET.", { status: 405, headers: corsHeaders() });
    }

    const url = new URL(request.url);
    const target = new URL(TARGET);
    for (const key of ALLOWED_PARAMS) {
      const value = url.searchParams.get(key);
      if (value && /^[A-Za-z0-9_-]{1,30}$/.test(value)) target.searchParams.set(key, value);
    }
    target.searchParams.set("LangSetCMS", "it");

    try {
      const upstream = await fetch(target.toString(), {
        headers: {
          "User-Agent": "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36",
          "Accept-Language": "it-IT,it;q=0.9",
        },
        cf: { cacheTtl: CACHE_SECONDS, cacheEverything: true },
      });
      const body = await upstream.text();
      return new Response(body, {
        status: upstream.status,
        headers: {
          "Content-Type": "text/html; charset=utf-8",
          "Cache-Control": `public, max-age=${CACHE_SECONDS}`,
          ...corsHeaders(),
        },
      });
    } catch (err) {
      return new Response(`Napaka pri povezavi s turismofvg.it: ${err}`, {
        status: 502,
        headers: { "Content-Type": "text/plain; charset=utf-8", ...corsHeaders() },
      });
    }
  },
};
