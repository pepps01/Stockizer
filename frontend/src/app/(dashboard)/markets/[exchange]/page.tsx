import { ExchangeView, type ExchangeInitial } from "@/components/market/ExchangeView";
import { cachedGet } from "@/lib/server-api";

/** Rendered on the server with the listing already in the page (cached on
 *  Vercel for a minute), so the stocks appear as the page loads. */
export default async function ExchangePage({ params }: { params: Promise<{ exchange: string }> }) {
  const { exchange: code } = await params;
  const [listing, movers] = await Promise.all([
    cachedGet<ExchangeInitial["listing"]>(`/api/exchanges/${encodeURIComponent(code)}`),
    cachedGet<ExchangeInitial["movers"]>(`/api/movers?${new URLSearchParams({ exchange: code, limit: "4" })}`),
  ]);
  return <ExchangeView key={code} code={code} initial={{ listing, movers }} />;
}
