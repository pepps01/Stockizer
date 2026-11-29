import { API_BASE_URL } from "./api";

/** How long Vercel may reuse a market response before refetching it. */
export const MARKET_REVALIDATE_SECONDS = 60;

/** How long a page render waits for the API before sending the page without
 *  data (the browser then loads it). The fetch keeps going and fills the cache. */
const RENDER_WAIT_MS = 5000;

/**
 * GET a public API path on the server, cached by Next.js for `revalidate`
 * seconds, so market pages arrive with their data already in the HTML. Returns
 * null when the API is slow or unreachable (e.g. waking from sleep); the page
 * then falls back to loading in the browser.
 */
export async function cachedGet<T>(path: string, revalidate = MARKET_REVALIDATE_SECONDS): Promise<T | null> {
  const request = fetch(`${API_BASE_URL}${path}`, { next: { revalidate } })
    .then((res) => (res.ok ? (res.json() as Promise<T>) : null))
    .catch(() => null);
  const timeout = new Promise<null>((resolve) => setTimeout(() => resolve(null), RENDER_WAIT_MS));
  return Promise.race([request, timeout]);
}
