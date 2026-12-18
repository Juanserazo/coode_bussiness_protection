"""SQLAlchemy adapters for account identities and company scope."""
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError

from ...domain.accounts import Actor, Company as CompanyAccess, ProviderIdentity
from .models import Account, Company, Membership


def company_scope(actor):
    return or_(
        Company.owner_id == actor.id,
        Company.id.in_(select(Membership.company_id).where(Membership.account_id == actor.id)),
    )


def lock_account(db, account_id):
    db.execute(update(Account).where(Account.id == account_id).values(id=Account.id))


def account_view(account):
    if account is None or not account.issuer or not account.subject:
        return None
    return Actor(account.id, account.username, account.issuer, account.subject, account.is_staff)


class SqlAccounts:
    def __init__(self, db):
        self.db = db

    def get(self, account_id: int) -> Actor | None:
        return account_view(self.db.get(Account, account_id))

    def resolve_identity(self, identity: ProviderIdentity) -> Actor:
        query = select(Account).where(Account.issuer == identity.issuer, Account.subject == identity.subject)
        account = self.db.scalar(query)
        if account is None:
            account = Account(
                username=identity.username, issuer=identity.issuer, subject=identity.subject, is_staff=False,
            )
            self.db.add(account)
            try:
                self.db.commit()
            except IntegrityError:
                self.db.rollback()
                account = self.db.scalar(query)
                if account is None:
                    raise
        actor = account_view(account)
        if actor is None:
            raise RuntimeError("The resolved account does not have a provider identity.")
        return actor


class SqlCompanyAccess:
    def __init__(self, db):
        self.db = db

    def find_company(self, actor: Actor) -> CompanyAccess | None:
        if actor.is_staff:
            return None
        company = self.db.scalar(select(Company).where(company_scope(actor)))
        return CompanyAccess(company.id, company.owner_id, company.name) if company else None
