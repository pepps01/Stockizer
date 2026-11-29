"""Read models for the TradingView-style market pages: index board, movers,
exchange listings, the symbol page and chart history."""

import threading
import time
from collections.abc import Callable
from datetime import date, timedelta

from app.analytics.style import STOCK_TYPES
from app.contracts.analytics import IStyleClassifier, ITechnicalAnalyzer
from app.contracts.repositories import ICatalogRepository, IMarketSnapshotRepository
from app.contracts.services import IMarketBoard, IMarketDataService
from app.domain.errors import NotFoundError, ValidationError
from app.models.base import utcnow


class MarketBoard(IMarketBoard):
    TECHNICALS_LOOKBACK_DAYS = 430
    ANALYTICS_TTL_SECONDS = 600
    # A snapshot older than this is still served, and queued for the warmer.
    SNAPSHOT_FRESH_SECONDS = 240
    REFRESH_PER_WARM = 12  # queued snapshots rebuilt per warmer run
    HISTORY_RANGES = {"1M": 31, "3M": 92, "6M": 183, "1Y": 366, "5Y": 5 * 366, "10Y": 10 * 366}

    # The catalog doesn't record index membership, so an index lists the stocks
    # Stockiser covers in its market: its home country, or these countries.
    INDEX_MARKETS = {
        "^STOXX50E": ("DE", "FR", "NL", "ES", "IT"),  # Euro STOXX 50 spans the eurozone
        "^VIX": (),  # a volatility index, not a basket of stocks
    }
    FUNDAMENTAL_FIELDS = ("market_cap", "pe_ratio", "forward_pe", "price_to_book", "dividend_yield", "revenue_growth", "earnings_growth")

    def __init__(
        self,
        catalog: ICatalogRepository,
        market_data: IMarketDataService,
        analyzer: ITechnicalAnalyzer,
        styles: IStyleClassifier,
        snapshots: IMarketSnapshotRepository | None = None,
    ):
        self._catalog = catalog
        self._data = market_data
        self._analyzer = analyzer
        self._styles = styles
        self._analytics: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()
        self._snapshots = snapshots
        self._snap: dict[str, tuple[float, object]] = {}
        self._builders: dict[str, Callable[[], object]] = {}
        self._wanted: set[str] = set()

    # ---- boards --------------------------------------------------------------------------

    def indices(self, *, country_code: str | None = None) -> list[dict]:
        code = (country_code or "").upper() or None
        return self._snapshot(f"indices:{code or '*'}", lambda: self._build_indices(code))

    def _build_indices(self, country_code: str | None) -> list[dict]:
        return self._rows(self._catalog.tickers(kind="index", country_code=country_code), analytics=True)

    def exchange_listing(self, code: str) -> dict:
        exchange = self._catalog.exchange(code)
        if exchange is None:
            raise NotFoundError("Exchange not found")
        code = exchange.code
        listing = self._snapshot(f"exchange:{code}", lambda: self._build_exchange_listing(code))
        # Open / closed and local time are always current, whatever the snapshot's age.
        return {**listing, "exchange": {**listing["exchange"], **self._data.market_status(exchange)}}

    def _build_exchange_listing(self, code: str) -> dict:
        exchange = self._catalog.exchange(code)
        if exchange is None:
            raise NotFoundError("Exchange not found")
        return {
            "exchange": {**exchange.to_dict(), **self._data.market_status(exchange)},
            "indices": self._rows(self._catalog.tickers(kind="index", exchange_code=exchange.code), analytics=False),
            "stocks": self._rows(self._catalog.tickers(kind="stock", exchange_code=exchange.code), analytics=True),
        }

    def movers(self, *, country_code: str | None = None, exchange_code: str | None = None, limit: int = 6) -> dict:
        country = (country_code or "").upper() or None
        exchange = (exchange_code or "").upper() or None
        key = f"movers:{country or '*'}:{exchange or '*'}:{limit}"
        return self._snapshot(key, lambda: self._build_movers(country, exchange, limit))

    def _build_movers(self, country_code: str | None, exchange_code: str | None, limit: int) -> dict:
        tickers = self._catalog.tickers(kind="stock", country_code=country_code, exchange_code=exchange_code)
        quotes = self._data.quotes(tickers)
        rows = []
        for t in tickers:
            q = quotes.get(t.symbol)
            if not q or q.get("change_percent") is None:
                continue
            day_range = (q["high"] - q["low"]) / q["low"] * 100 if q.get("low") else 0.0
            rows.append({**t.to_dict(), "quote": q, "range_percent": day_range})

        def top(key, *, reverse=True, keep=lambda r: True):
            return sorted((r for r in rows if keep(r)), key=key, reverse=reverse)[:limit]

        change = lambda r: r["quote"]["change_percent"]  # noqa: E731
        return {
            "highest_volume": top(lambda r: r["quote"]["volume"] or 0),
            "most_volatile": top(lambda r: max(r["range_percent"], abs(change(r)))),
            "gainers": top(change, keep=lambda r: change(r) > 0),
            "losers": top(change, reverse=False, keep=lambda r: change(r) < 0),
            "universe_size": len(rows),
        }

    def symbol_detail(self, symbol: str) -> dict:
        ticker = self._require_ticker(symbol)
        quote = self._data.quotes([ticker]).get(ticker.symbol)
        bars = self._data.history_one(ticker, date.today() - timedelta(days=self.TECHNICALS_LOOKBACK_DAYS))
        fundamentals = self._data.fundamentals(ticker, quote["price"] if quote else None)
        if len(bars):
            year = bars.tail(252)
            fundamentals = {
                **fundamentals,
                "fifty_two_week_high": fundamentals.get("fifty_two_week_high") or float(year["high"].max()),
                "fifty_two_week_low": fundamentals.get("fifty_two_week_low") or float(year["low"].min()),
                "avg_volume_30d": float(bars["volume"].tail(30).mean()),
            }
        return {
            "ticker": ticker.to_dict(),
            "exchange": {**ticker.exchange.to_dict(), **self._data.market_status(ticker.exchange)},
            "quote": quote,
            "fundamentals": fundamentals,
            "technicals": self._analyzer.rating(bars),
            "performance": self._analyzer.performance(bars),
        }

    def index_members(self, symbol: str) -> dict:
        index = self._require_ticker(symbol)
        return self._snapshot(f"members:{index.symbol}", lambda: self._build_index_members(index.symbol))

    def _build_index_members(self, symbol: str) -> dict:
        index, countries, stocks = self._index_universe(symbol)
        return {
            "index": index.to_dict(),
            "countries": list(countries),
            "stocks": self._rows(stocks, analytics=True),
        }

    def index_financials(self, symbol: str) -> dict:
        """The index's stocks split into growth / value (judged within each exchange)
        and equity (all of them), with the fundamentals behind the split."""
        index = self._require_ticker(symbol)
        return self._snapshot(f"financials:{index.symbol}", lambda: self._build_index_financials(index.symbol))

    def _build_index_financials(self, symbol: str) -> dict:
        index, countries, stocks = self._index_universe(symbol)
        fundamentals = self._data.fundamentals_many(stocks)
        quotes = self._data.quotes(stocks)
        styles: dict[str, dict] = {}
        for code in {t.exchange.code for t in stocks}:
            on_exchange = {t.symbol: fundamentals.get(t.symbol, {}) for t in stocks if t.exchange.code == code}
            styles.update(self._styles.classify(on_exchange))

        entries = []
        for t in stocks:
            f = fundamentals.get(t.symbol) or {}
            entries.append({
                **t.to_dict(),
                "quote": quotes.get(t.symbol),
                **styles.get(t.symbol, {"style": None, "style_score": None}),
                "fundamentals": {k: f.get(k) for k in self.FUNDAMENTAL_FIELDS},
            })

        def score(e, default):
            return e["style_score"] if e["style_score"] is not None else default

        segments = {
            "growth": sorted((e for e in entries if e["style"] == "growth"), key=lambda e: -score(e, 0)),
            "value": sorted((e for e in entries if e["style"] == "value"), key=lambda e: score(e, 0)),
            "equity": sorted(entries, key=lambda e: -((e["fundamentals"]["market_cap"]) or 0)),
        }
        return {
            "index": index.to_dict(),
            "countries": list(countries),
            "segments": [{"key": key, **STOCK_TYPES[key], "stocks": segments[key]} for key in ("growth", "value", "equity")],
            "unclassified": sum(1 for e in entries if e["style"] is None),
        }

    def _index_universe(self, symbol: str):
        index = self._require_ticker(symbol)
        if index.kind != "index":
            raise ValidationError("Only indices list member stocks")
        countries = self.INDEX_MARKETS.get(index.symbol, (index.exchange.country_code,))
        stocks = [t for code in countries for t in self._catalog.tickers(kind="stock", country_code=code)]
        return index, countries, stocks

    def history(self, symbol: str, range_key: str) -> dict:
        ticker = self._require_ticker(symbol)
        range_key = (range_key or "1Y").upper()
        today = date.today()
        if range_key == "YTD":
            start = date(today.year, 1, 1)
        elif range_key in self.HISTORY_RANGES:
            start = today - timedelta(days=self.HISTORY_RANGES[range_key])
        else:
            raise ValidationError(f"range must be one of {', '.join([*self.HISTORY_RANGES, 'YTD'])}")
        bars = self._data.history_one(ticker, start)
        return {
            "symbol": ticker.symbol,
            "range": range_key,
            "data_source": self._data.source_name(ticker),
            "bars": [
                {"time": ts.isoformat(), "open": r.open, "high": r.high, "low": r.low, "close": r.close, "volume": r.volume}
                for ts, r in bars.iterrows()
            ],
        }

    def warm(self, *, start: int = 0, count: int | None = None) -> int:
        """Pre-load remote history and quotes so no visitor pays for the first
        download: the home boards, then `count` exchanges from position `start`
        (all of them when count is None). Returns where the next call should start."""
        self._snapshot("indices:*", lambda: self._build_indices(None), force=True)
        self._snapshot("movers:*:*:6", lambda: self._build_movers(None, None, 6), force=True)
        codes = [e.code for e in self._catalog.exchanges()]
        nxt = 0
        if codes:
            batch = codes if count is None else [codes[(start + i) % len(codes)] for i in range(min(count, len(codes)))]
            for code in batch:
                self._snapshot(f"exchange:{code}", lambda c=code: self._build_exchange_listing(c), force=True)
            nxt = 0 if count is None else (start + len(batch)) % len(codes)
        self.refresh_stale()
        return nxt

    def refresh_stale(self, limit: int | None = None) -> int:
        """Rebuilds snapshots that visitors were served stale (oldest request first)."""
        with self._lock:
            keys = [k for k in self._wanted if k in self._builders][: limit or self.REFRESH_PER_WARM]
            builders = {k: self._builders[k] for k in keys}
        for key, build in builders.items():
            try:
                self._snapshot(key, build, force=True)
            except Exception:
                with self._lock:
                    self._wanted.discard(key)
        return len(builders)

    def invalidate(self) -> None:
        """Forgets every snapshot (e.g. after an admin hides a listing)."""
        with self._lock:
            self._snap.clear()
            self._wanted.clear()
        if self._snapshots:
            self._snapshots.clear()

    def _snapshot(self, key: str, build: Callable[[], object], *, force: bool = False):
        """Serve the latest computed response for `key`: from memory, else the
        database (after a restart), else compute it now. A stale one is still
        served and queued for the warmer, so requests never wait on a rebuild."""
        with self._lock:
            self._builders[key] = build
            hit = None if force else self._snap.get(key)
        if hit is not None:
            if time.time() - hit[0] > self.SNAPSHOT_FRESH_SECONDS:
                with self._lock:
                    self._wanted.add(key)
            return hit[1]
        if not force and self._snapshots is not None:
            stored = self._snapshots.get(key)
            if stored is not None:
                computed_at, payload = stored
                at = time.time() - max(0.0, (utcnow() - computed_at).total_seconds())
                with self._lock:
                    self._snap[key] = (at, payload)
                    if time.time() - at > self.SNAPSHOT_FRESH_SECONDS:
                        self._wanted.add(key)
                return payload
        payload = build()
        with self._lock:
            self._snap[key] = (time.time(), payload)
            self._wanted.discard(key)
        if self._snapshots is not None:
            self._snapshots.put(key, payload)
        return payload

    # ---- internals -----------------------------------------------------------------------

    def _require_ticker(self, symbol: str):
        ticker = self._catalog.ticker(symbol)
        if ticker is None:
            raise NotFoundError("Symbol not found")
        return ticker

    def _rows(self, tickers: list, *, analytics: bool) -> list[dict]:
        quotes = self._data.quotes(tickers)
        computed = self._analytics_for(tickers) if analytics else {}
        return [{**t.to_dict(), "quote": quotes.get(t.symbol), **computed.get(t.symbol, {})} for t in tickers]

    def _analytics_for(self, tickers: list) -> dict[str, dict]:
        """Technical rating + trailing performance per symbol, memoised briefly —
        they only move with the daily bars, which refresh every few minutes."""
        now = time.time()
        with self._lock:
            stale = [t for t in tickers if now - self._analytics.get(t.symbol, (0.0, None))[0] > self.ANALYTICS_TTL_SECONDS]
        if stale:
            history = self._data.history(stale, date.today() - timedelta(days=self.TECHNICALS_LOOKBACK_DAYS))
            fresh = {}
            for t in stale:
                bars = history.get(t.symbol)
                rating = self._analyzer.rating(bars)
                fresh[t.symbol] = (
                    now,
                    {
                        "technicals": {k: rating.get(k) for k in ("summary", "label", "moving_averages", "ma_label", "oscillators", "osc_label")},
                        "performance": self._analyzer.performance(bars),
                    },
                )
            with self._lock:
                self._analytics.update(fresh)
        with self._lock:
            return {t.symbol: self._analytics[t.symbol][1] for t in tickers}
