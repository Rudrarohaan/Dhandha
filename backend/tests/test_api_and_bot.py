"""End-to-end FastAPI API + Telegram Bot consistency tests."""

from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.seed import seed_demo_shop
from tests.conftest import rs


def test_api_onboarding_post_books_and_closing(tmp_path, monkeypatch):
    # Point DB to a temporary SQLite file for TestClient lifespan
    db_file = tmp_path / "test_api.db"
    monkeypatch.setattr("app.config.settings.database_url", f"sqlite:///{db_file}")
    monkeypatch.setattr("app.config.settings.telegram_mode", "disabled")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app import db as db_mod

    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", TestSession)
    monkeypatch.setattr("app.main.engine", test_engine)

    with TestClient(app) as client:
        onboard = client.post(
            "/api/onboarding",
            json={
                "email": "shop@example.com",
                "password": "password123",
                "business_name": "Test Kirana",
                "owner_name": "Kishore",
                "business_type": "Kirana",
                "mobile": "9811111111",
                "start_date": "2026-11-28",
                "opening_cash": rs(10_000),
                "opening_bank": rs(20_000),
                "customer_openings": [{"name": "Sita", "opening_balance": rs(1_000)}],
                "supplier_openings": [{"name": "Gupta", "opening_balance": rs(1_500)}],
            },
        )
        assert onboard.status_code == 201
        token = onboard.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Create Ramesh + Mohan
        ramesh = client.post(
            "/api/parties", json={"name": "Ramesh", "party_type": "SUPPLIER"}, headers=headers
        ).json()
        mohan = client.post(
            "/api/parties", json={"name": "Mohan", "party_type": "CUSTOMER"}, headers=headers
        ).json()

        # Post partially paid credit sale to Mohan
        sale_res = client.post(
            "/api/transactions",
            json={
                "txn_type": "CREDIT_SALE",
                "txn_date": "2026-11-28",
                "total_amount": rs(5_000),
                "payment_mode": "CASH",
                "cash_paid_amount": rs(2_000),
                "party_id": mohan["party_id"],
                "description": "Counter partial payment",
                "idempotency_key": "api-1",
            },
            headers=headers,
        )
        assert sale_res.status_code == 201
        assert sale_res.json()["credit_amount"] == rs(3_000)

        # Replay idempotency key returns identical txn id
        replay = client.post(
            "/api/transactions",
            json={
                "txn_type": "CREDIT_SALE",
                "txn_date": "2026-11-28",
                "total_amount": rs(5_000),
                "payment_mode": "CASH",
                "cash_paid_amount": rs(2_000),
                "party_id": mohan["party_id"],
                "description": "Counter partial payment",
                "idempotency_key": "api-1",
            },
            headers=headers,
        )
        assert replay.status_code == 201
        assert replay.json()["id"] == sale_res.json()["id"]

        # Preview & finalize closing
        prev = client.post(
            "/api/closings/preview",
            json={
                "closing_date": "2026-11-28",
                "actual_cash": rs(15_000),
                "actual_bank": rs(22_000),
            },
            headers=headers,
        )
        assert prev.status_code == 200
        assert prev.json()["net_sales"] == rs(10_000)  # 5k cash + 2k bank + 3k credit

        fin = client.post(
            "/api/closings/finalize",
            json={
                "closing_date": "2026-11-28",
                "actual_cash": rs(15_000),
                "actual_bank": rs(22_000),
            },
            headers=headers,
        )
        assert fin.status_code == 200
        assert fin.json()["status"] == "COMPLETED"

        # Overview reflects closed day exactly
        ov = client.get(
            "/api/overview?start_date=2026-11-28&end_date=2026-11-28", headers=headers
        ).json()
        assert ov["sales_total"] == rs(10_000)
        assert ov["cash_balance"] == rs(15_000)
        assert ov["bank_balance"] == rs(22_000)
        assert ov["customer_outstanding"] == rs(4_000)  # Sita 1k + Mohan 3k
        assert ov["supplier_outstanding"] == rs(1_500)
        assert ramesh["balance"] == 0


def test_seed_demo_shop_invariants(db_session):
    biz = seed_demo_shop(db_session, end_day=date(2026, 11, 28))
    assert biz.name == "Laxmi Kirana & General Store"


def test_party_edit_and_delete_requires_cleared_dues(tmp_path, monkeypatch):
    db_file = tmp_path / "test_party_crud.db"
    monkeypatch.setattr("app.config.settings.database_url", f"sqlite:///{db_file}")
    monkeypatch.setattr("app.config.settings.telegram_mode", "disabled")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app import db as db_mod

    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", TestSession)
    monkeypatch.setattr("app.main.engine", test_engine)

    with TestClient(app) as client:
        onboard = client.post(
            "/api/onboarding",
            json={
                "email": "party@example.com",
                "password": "password123",
                "business_name": "Party CRUD Kirana",
                "owner_name": "Owner",
                "business_type": "Kirana",
                "mobile": "9811112222",
                "start_date": "2026-11-28",
                "opening_cash": rs(10_000),
                "opening_bank": rs(10_000),
                "supplier_openings": [{"name": "Gupta", "opening_balance": rs(1_500)}],
            },
        )
        assert onboard.status_code == 201
        headers = {"Authorization": f"Bearer {onboard.json()['access_token']}"}

        parties = client.get("/api/parties?party_type=SUPPLIER", headers=headers).json()
        gupta = parties[0]

        # Edit supplier name & phone
        upd = client.patch(
            f"/api/parties/{gupta['party_id']}",
            json={"name": "Gupta Wholesale", "phone": "9998887776"},
            headers=headers,
        )
        assert upd.status_code == 200
        assert upd.json()["name"] == "Gupta Wholesale"
        assert upd.json()["phone"] == "9998887776"

        # Cannot delete while dues of 1,500 remain
        blocked = client.delete(f"/api/parties/{gupta['party_id']}", headers=headers)
        assert blocked.status_code == 409

        # Pay off Gupta in full -> balance becomes 0 -> delete succeeds (soft-archive)
        pay = client.post(
            "/api/transactions",
            json={
                "txn_type": "SUPPLIER_PAYMENT",
                "txn_date": "2026-11-28",
                "total_amount": rs(1_500),
                "payment_mode": "CASH",
                "cash_paid_amount": rs(1_500),
                "party_id": gupta["party_id"],
                "idempotency_key": "clear-gupta",
            },
            headers=headers,
        )
        assert pay.status_code == 201

        deleted = client.delete(f"/api/parties/{gupta['party_id']}", headers=headers)
        assert deleted.status_code == 200

        remaining = client.get("/api/parties?party_type=SUPPLIER", headers=headers).json()
        assert remaining == []


def test_password_reset_and_change_flows(tmp_path, monkeypatch):
    db_file = tmp_path / "test_pw_reset.db"
    monkeypatch.setattr("app.config.settings.database_url", f"sqlite:///{db_file}")
    monkeypatch.setattr("app.config.settings.telegram_mode", "disabled")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app import db as db_mod

    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    monkeypatch.setattr(db_mod, "engine", test_engine)
    monkeypatch.setattr(db_mod, "SessionLocal", TestSession)
    monkeypatch.setattr("app.main.engine", test_engine)

    with TestClient(app) as client:
        onboard = client.post(
            "/api/onboarding",
            json={
                "email": "resetshop@example.com",
                "password": "oldpassword1",
                "business_name": "Reset Kirana",
                "owner_name": "Anil",
                "business_type": "Kirana",
                "mobile": "+91 9822223333",
                "start_date": "2026-11-28",
                "opening_cash": rs(5_000),
                "opening_bank": rs(5_000),
            },
        )
        assert onboard.status_code == 201
        token = onboard.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Change password while logged in rejects wrong current password
        bad_chg = client.post(
            "/api/auth/change-password",
            json={"current_password": "wrong", "new_password": "newpassword1"},
            headers=headers,
        )
        assert bad_chg.status_code == 400

        # Change password succeeds with valid current password
        ok_chg = client.post(
            "/api/auth/change-password",
            json={"current_password": "oldpassword1", "new_password": "midpassword2"},
            headers=headers,
        )
        assert ok_chg.status_code == 200
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "resetshop@example.com", "password": "midpassword2"},
            ).status_code
            == 200
        )

        # Forgot password rejects unknown email
        bad_forgot = client.post(
            "/api/auth/forgot-password",
            json={"email": "nobody@example.com"},
        )
        assert bad_forgot.status_code == 404

        # Forgot password uses email only and issues single-use dev_preview code when no SMTP/Telegram
        forgot = client.post(
            "/api/auth/forgot-password",
            json={"email": "resetshop@example.com"},
        )
        assert forgot.status_code == 200
        data = forgot.json()
        assert data["delivery_channel"] == "dev_preview"
        code = data["dev_reset_code"]
        assert code and len(code) == 6

        # Wrong reset code rejected
        bad_reset = client.post(
            "/api/auth/reset-password",
            json={"email": "resetshop@example.com", "code": "000000", "new_password": "finalpass99"},
        )
        assert bad_reset.status_code == 400

        # Valid reset code updates password and consumes token
        ok_reset = client.post(
            "/api/auth/reset-password",
            json={"email": "resetshop@example.com", "code": code, "new_password": "finalpass99"},
        )
        assert ok_reset.status_code == 200

        # Replaying consumed token fails
        replay_reset = client.post(
            "/api/auth/reset-password",
            json={"email": "resetshop@example.com", "code": code, "new_password": "otherpass99"},
        )
        assert replay_reset.status_code == 400

        # Old password fails, new password logs in
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "resetshop@example.com", "password": "midpassword2"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "resetshop@example.com", "password": "finalpass99"},
            ).status_code
            == 200
        )

        # If Telegram is linked and enabled, code goes via Telegram and is omitted from HTTP response
        with TestSession() as db:
            from sqlalchemy import select
            from app.models.business import TelegramLink, User

            user = db.scalar(select(User).where(User.email == "resetshop@example.com"))
            db.add(
                TelegramLink(
                    business_id=user.business_id,
                    user_id=user.id,
                    chat_id="123456789",
                )
            )
            db.commit()

        sent_payloads = []
        monkeypatch.setattr("app.config.settings.telegram_mode", "polling")
        monkeypatch.setattr("app.config.settings.telegram_bot_token", "dummy-token")
        monkeypatch.setattr(
            "app.api.auth._send_telegram_reset_code",
            lambda chat_id, biz_name, otp: sent_payloads.append((chat_id, biz_name, otp)) or True,
        )

        tg_forgot = client.post(
            "/api/auth/forgot-password",
            json={"email": "resetshop@example.com"},
        )
        assert tg_forgot.status_code == 200
        tg_data = tg_forgot.json()
        assert tg_data["delivery_channel"] == "telegram"
        assert tg_data["dev_reset_code"] is None
        assert len(sent_payloads) == 1
        assert sent_payloads[0][0] == "123456789"

        assert (
            client.post(
                "/api/auth/reset-password",
                json={
                    "email": "resetshop@example.com",
                    "code": sent_payloads[0][2],
                    "new_password": "tgresetpass1",
                },
            ).status_code
            == 200
        )

        # If SMTP email sending is active, it takes priority and omits dev_reset_code
        emailed_payloads = []
        monkeypatch.setattr(
            "app.api.auth._send_email_reset_code",
            lambda to_email, biz_name, otp: emailed_payloads.append((to_email, biz_name, otp)) or True,
        )
        email_forgot = client.post(
            "/api/auth/forgot-password",
            json={"email": "resetshop@example.com"},
        )
        assert email_forgot.status_code == 200
        assert email_forgot.json()["delivery_channel"] == "email"
        assert email_forgot.json()["dev_reset_code"] is None
        assert len(emailed_payloads) == 1
        assert emailed_payloads[0][0] == "resetshop@example.com"


def test_vercel_database_url_resolution_and_ephemeral_guard(monkeypatch):
    from app.db import (
        is_ephemeral_vercel_db,
        normalize_database_url,
        resolve_configured_database_url,
    )

    normalized = normalize_database_url(
        "postgres://user:pass@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require&pgbouncer=true&supa=base-pooler.x"
    )
    assert normalized == (
        "postgresql+psycopg://user:pass@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require"
    )

    monkeypatch.setenv("POSTGRES_URL", "postgres://u:p@host:5432/db?sslmode=require")
    monkeypatch.setattr("app.config.settings.database_url", "sqlite:///./business_saathi.db")
    assert (
        resolve_configured_database_url()
        == "postgres://u:p@host:5432/db?sslmode=require"
    )
    monkeypatch.setenv("VERCEL", "1")
    assert not is_ephemeral_vercel_db()

    monkeypatch.delenv("POSTGRES_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PRISMA_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL_NON_POOLING", raising=False)
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    assert is_ephemeral_vercel_db()

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["database_backend"] == "unconfigured_vercel_sqlite"

        blocked = client.post(
            "/api/auth/login",
            json={"email": "a@b.com", "password": "secret"},
        )
        assert blocked.status_code == 503
        assert "DATABASE_URL" in blocked.json()["detail"]
