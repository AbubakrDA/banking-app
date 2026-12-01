import inspect
import pytest

from app.core.auth import AuthenticatedUser
from app.services.banking.service import AccessDeniedError, BankingService, ResourceNotFoundError
from app.services.tools.domains import accounts as accounts_domain
from app.services.tools.domains import credit as credit_domain
from app.services.tools.domains import transactions as transactions_domain


def _user(user_id: str, role: str, tenant_id: str) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id,
        email=f"{user_id}@bank.local",
        role=role,
        tenant_id=tenant_id,
    )


def test_domain_modules_expose_only_own_tools_and_never_query_db_directly() -> None:
    assert set(accounts_domain.DOMAIN_TOOLS.keys()) == {
        "get_balances",
        "get_account_detail",
        "search_customers",
    }
    assert set(transactions_domain.DOMAIN_TOOLS.keys()) == {
        "get_recent_transactions",
        "create_transfer",
        "decide_transfer_approval",
    }
    assert set(credit_domain.DOMAIN_TOOLS.keys()) == {
        "list_cards",
        "block_card",
        "get_credit_card_summary",
    }

    for mod in (accounts_domain, transactions_domain, credit_domain):
        src = inspect.getsource(mod)
        assert "sqlalchemy" not in src.lower()
        assert ".execute(" not in src


@pytest.mark.asyncio
async def test_accounts_domain_roles_ownership_and_field_visibility() -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_dom_acct_01"
    async for db in app.dependency_overrides[get_db]():
        await BankingService.bank_api.seed_dev_data(db, tenant)
        await db.commit()

        # 1. HR and Marketing roles refused
        for role in ("hr", "marketing"):
            with pytest.raises(AccessDeniedError):
                await accounts_domain.execute(
                    db=db,
                    user=_user(f"{role}_1", role, tenant),
                    tool_name="get_balances",
                    params={},
                )

        # 2. Customer cannot read another customer's account
        cust1 = _user("cust_user_01", "customer", tenant)
        with pytest.raises(ResourceNotFoundError):
            await accounts_domain.execute(
                db=db,
                user=cust1,
                tool_name="get_account_detail",
                params={"account_id": f"acct_{tenant}_03"},
            )

        # 3. Customer output only exposes customer-visible fields (no customer_id or hash)
        out_cust = await accounts_domain.execute(
            db=db, user=cust1, tool_name="get_balances", params={}
        )
        assert len(out_cust["accounts"]) == 2
        for acct in out_cust["accounts"]:
            assert "customer_id" not in acct
            assert "account_number_hash" not in acct

        # 4. Customer cannot invoke staff-only search_customers
        with pytest.raises(AccessDeniedError):
            await accounts_domain.execute(
                db=db,
                user=cust1,
                tool_name="search_customers",
                params={"query": "Layla"},
            )

        # 5. Staff with written reason receives staff-visible fields (includes customer_id)
        emp = _user("emp_1", "employee", tenant)
        out_staff = await accounts_domain.execute(
            db=db,
            user=emp,
            tool_name="get_balances",
            params={"reason": "Quarterly compliance review"},
        )
        assert len(out_staff["accounts"]) == 3
        assert "customer_id" in out_staff["accounts"][0]
        assert "account_number_hash" not in out_staff["accounts"][0]
        break


@pytest.mark.asyncio
async def test_transactions_domain_roles_and_field_visibility() -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_dom_tx_01"
    async for db in app.dependency_overrides[get_db]():
        await BankingService.bank_api.seed_dev_data(db, tenant)
        await db.commit()

        # HR refused
        with pytest.raises(AccessDeniedError):
            await transactions_domain.execute(
                db=db,
                user=_user("hr_1", "hr", tenant),
                tool_name="get_recent_transactions",
                params={},
            )

        # Customer sees own transactions without internal customer_id/account_id
        cust1 = _user("cust_user_01", "customer", tenant)
        res = await transactions_domain.execute(
            db=db, user=cust1, tool_name="get_recent_transactions", params={}
        )
        assert len(res["transactions"]) >= 1
        assert "customer_id" not in res["transactions"][0]

        # Customer reading another customer's account transactions -> 404 ResourceNotFoundError
        with pytest.raises(ResourceNotFoundError):
            await transactions_domain.execute(
                db=db,
                user=cust1,
                tool_name="get_recent_transactions",
                params={"account_id": f"acct_{tenant}_03"},
            )

        # Non-admin refused for decide_transfer_approval
        with pytest.raises(AccessDeniedError):
            await transactions_domain.execute(
                db=db,
                user=_user("emp_1", "employee", tenant),
                tool_name="decide_transfer_approval",
                params={"transfer_id": "tx_missing", "approve": True},
            )
        break


@pytest.mark.asyncio
async def test_credit_domain_roles_and_field_visibility() -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_dom_cred_01"
    async for db in app.dependency_overrides[get_db]():
        await BankingService.bank_api.seed_dev_data(db, tenant)
        await db.commit()

        # Marketing refused
        with pytest.raises(AccessDeniedError):
            await credit_domain.execute(
                db=db,
                user=_user("mkt_1", "marketing", tenant),
                tool_name="list_cards",
                params={},
            )

        # Employee refused from block_card (customer-only)
        with pytest.raises(AccessDeniedError):
            await credit_domain.execute(
                db=db,
                user=_user("emp_1", "employee", tenant),
                tool_name="block_card",
                params={"reason": "Testing block"},
            )

        # Customer sees only customer fields on list_cards (no customer_id)
        cust2 = _user("cust_user_02", "customer", tenant)
        res = await credit_domain.execute(
            db=db, user=cust2, tool_name="list_cards", params={}
        )
        assert len(res["cards"]) == 1
        assert res["cards"][0]["card_type"] == "credit"
        assert "customer_id" not in res["cards"][0]

        # Credit summary works for customer and reflects credit card
        summary = await credit_domain.execute(
            db=db, user=cust2, tool_name="get_credit_card_summary", params={}
        )
        assert summary["credit_card_count"] == 1
        break
