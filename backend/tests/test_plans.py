from datetime import timedelta

from werkzeug.security import generate_password_hash

from app.models import User
from app.models.base import utcnow


def _account(app, container, email, *, plan="free", admin=False, expires=None):
    with app.app_context():
        user = container.users.create(email=email, password_hash=generate_password_hash("supersecret"),
                                      first_name="T", last_name="U", is_verified=True)
        user.plan, user.is_admin, user.plan_expires_at = plan, admin, expires
        container.uow.commit()
        return user.id


def _login(client, email):
    token = client.post("/api/auth/login", json={"email": email, "password": "supersecret"}).get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_free_accounts_use_the_selector_but_not_the_optimizer_or_adviser(app, client, container):
    _account(app, container, "free@example.com")
    free = _login(client, "free@example.com")

    me = client.get("/api/auth/me", headers=free).get_json()["user"]
    assert me["plan"] == "free" and me["features"] == {"selector": True, "optimizer": False, "adviser": False}

    assert client.get("/api/selector/runs", headers=free).status_code == 200
    for method, path in (("get", "/api/optimizer/runs"), ("post", "/api/optimizer/runs"),
                         ("post", "/api/adviser/sessions")):
        res = getattr(client, method)(path, headers=free, json={})
        assert res.status_code == 403 and "Investor plan" in res.get_json()["error"]
    # Reading their own sessions and signals stays open.
    assert client.get("/api/adviser/sessions", headers=free).status_code == 200
    assert client.get("/api/adviser/signals", headers=free).status_code == 200


def test_investors_and_admins_have_access(app, client, container):
    _account(app, container, "inv@example.com", plan="investor")
    _account(app, container, "boss@example.com", admin=True)
    for email in ("inv@example.com", "boss@example.com"):
        headers = _login(client, email)
        assert client.get("/api/optimizer/runs", headers=headers).status_code == 200
        assert client.get("/api/auth/me", headers=headers).get_json()["user"]["features"]["adviser"] is True


def test_an_expired_investor_plan_counts_as_free(app, client, container):
    _account(app, container, "lapsed@example.com", plan="investor", expires=utcnow() - timedelta(days=1))
    headers = _login(client, "lapsed@example.com")
    assert client.get("/api/optimizer/runs", headers=headers).status_code == 403


def test_admins_grant_and_remove_the_investor_plan(app, client, container):
    _account(app, container, "boss@example.com", admin=True)
    uid = _account(app, container, "free@example.com")
    admin, free = _login(client, "boss@example.com"), _login(client, "free@example.com")

    res = client.patch(f"/api/admin/users/{uid}", headers=admin, json={"plan": "investor", "plan_expires_at": "2099-01-31"})
    assert res.status_code == 200 and res.get_json()["user"]["plan"] == "investor"
    assert res.get_json()["user"]["plan_expires_at"].startswith("2099-01-31")
    assert client.get("/api/optimizer/runs", headers=free).status_code == 200  # takes effect at once

    client.patch(f"/api/admin/users/{uid}", headers=admin, json={"plan": "free"})
    assert client.get("/api/optimizer/runs", headers=free).status_code == 403
    with app.app_context():
        from app.extensions import db

        assert db.session.get(User, uid).plan_expires_at is None  # moving to Free clears the expiry

    assert client.patch(f"/api/admin/users/{uid}", headers=admin, json={"plan": "gold"}).status_code == 400
    assert client.patch(f"/api/admin/users/{uid}", headers=admin, json={"plan_expires_at": "soon"}).status_code == 400
    assert client.patch(f"/api/admin/users/{uid}", headers=free, json={"plan": "investor"}).status_code == 403


def test_create_user_command_makes_a_free_account(app):
    result = app.test_cli_runner().invoke(args=["create-user", "bench@example.com", "--password", "supersecret"])
    assert "free plan" in result.output
    with app.app_context():
        user = User.query.filter_by(email="bench@example.com").one()
        assert user.plan == "free" and user.is_verified and not user.has_investor_access
