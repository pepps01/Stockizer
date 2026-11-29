import { MarketsView, type MarketsInitial } from "@/components/market/MarketsView";
import { cachedGet } from "@/lib/server-api";

/** Rendered on the server with the market data already in the page (cached
 *  on Vercel for a minute), so it appears as the page loads. */
export default async function MarketsPage({ searchParams }: { searchParams: Promise<{ country?: string }> }) {
  const { country: rawCountry } = await searchParams;
  const country = rawCountry?.toUpperCase() || null;
  const byCountry = country ? `?country=${encodeURIComponent(country)}` : "";
  const moversQuery = new URLSearchParams(country ? { country, limit: "6" } : { limit: "6" });

  const [indices, movers, exchanges] = await Promise.all([
    cachedGet<MarketsInitial["indices"]>(`/api/indices${byCountry}`),
    cachedGet<MarketsInitial["movers"]>(`/api/movers?${moversQuery}`),
    cachedGet<MarketsInitial["exchanges"]>(`/api/exchanges${byCountry}`),
  ]);

  // Keyed by country so switching countries starts from that country's server data.
  return <MarketsView key={country ?? "*"} country={country} initial={{ indices, movers, exchanges }} />;
}
