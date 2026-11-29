import time

from app.models import MarketSnapshot


def test_market_pages_are_served_from_a_snapshot(app, client, container):
    board = container.board
    calls = []
    original = board._build_indices
    board._build_indices = lambda code: calls.append(code) or original(code)

    first = client.get("/api/indices").get_json()
    second = client.get("/api/indices").get_json()
    assert first == second and len(calls) == 1  # second request did no work

    with app.app_context():
        from app.extensions import db

        assert db.session.get(MarketSnapshot, "indices:*") is not None  # saved for the next start-up


def test_a_new_process_reads_the_saved_snapshot(app, client, container):
    client.get("/api/exchanges/NGX")
    board = container.board
    board._snap.clear()  # as after a restart
    board._build_exchange_listing = lambda code: (_ for _ in ()).throw(AssertionError("should not rebuild"))
    res = client.get("/api/exchanges/NGX")
    assert res.status_code == 200 and res.get_json()["exchange"]["code"] == "NGX"
    assert "is_open" in res.get_json()["exchange"]  # status is always current


def test_stale_snapshots_are_served_then_refreshed_by_the_warmer(app, client, container):
    board = container.board
    client.get("/api/movers?limit=4")
    key = "movers:*:*:4"
    board._snap[key] = (time.time() - board.SNAPSHOT_FRESH_SECONDS - 5, board._snap[key][1])
    assert client.get("/api/movers?limit=4").status_code == 200
    assert key in board._wanted
    with app.app_context():
        assert board.refresh_stale() >= 1
    assert key not in board._wanted and time.time() - board._snap[key][0] < 5


def test_unknown_exchange_is_still_a_404(client):
    assert client.get("/api/exchanges/NOPE").status_code == 404
