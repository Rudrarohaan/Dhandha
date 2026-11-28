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
