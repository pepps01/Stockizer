"use client";

import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { useAsync } from "@/lib/use-async";
import type { Exchange, MarketRow, Movers } from "@/lib/types";
import { CountrySelector } from "@/components/market/CountrySelector";
import { MarketTable } from "@/components/market/MarketTable";
import { MoversBoard } from "@/components/market/MoversBoard";
import { ExchangeGrid } from "@/components/market/ExchangeGrid";
import { Flag } from "@/components/ui/Flag";
import { EmptyState, ErrorNote, PageHeader, PageShell } from "@/components/ui/primitives";

export interface MarketsInitial {
  indices: { indices: MarketRow[] } | null;
  movers: Movers | null;
  exchanges: { exchanges: Exchange[] } | null;
}

/** World or country market page. Starts from the data the server rendered it
 *  with; prices then stream live, and anything missing loads in the browser. */
export function MarketsView({ country, initial }: { country: string | null; initial: MarketsInitial }) {
  const router = useRouter();

  const indices = useAsync(() => api.indices(country), [country], initial.indices);
  const movers = useAsync(() => api.movers({ country, limit: 6 }), [country], initial.movers);
  const exchanges = useAsync(() => api.exchanges(country), [country], initial.exchanges);
  const countryName = exchanges.data?.exchanges[0]?.country;

  return (
    <PageShell>
      <PageHeader
        icon={country ? <Flag code={country} size={44} /> : undefined}
        title={country ? `${countryName ?? country} stock market` : "World stock markets"}
        subtitle="Major indices, the day's movers and every covered exchange. Prices stream live; markets without a free feed are clearly marked as simulated."
        actions={<CountrySelector value={country} onChange={(code) => router.replace(code ? `/markets?country=${code}` : "/markets")} />}
      />

      <ErrorNote message={indices.error || movers.error || exchanges.error} />

      <section className="border-t border-border pt-5">
        <h2 className="label-caps mb-4">{country ? "Indices" : "Major world indices"}</h2>
        {indices.data && !indices.data.indices.length ? (
          <EmptyState title="No index tracked for this country yet" />
        ) : (
          <MarketTable rows={indices.data?.indices ?? null} loading={indices.loading} showCountry={!country} />
        )}
      </section>

      <section className="mt-8">
        <MoversBoard movers={movers.data} loading={movers.loading} />
      </section>

      <section className="mt-10">
        <h2 className="label-caps mb-4">Exchanges</h2>
        <ExchangeGrid exchanges={exchanges.data?.exchanges ?? []} />
      </section>
    </PageShell>
  );
}
