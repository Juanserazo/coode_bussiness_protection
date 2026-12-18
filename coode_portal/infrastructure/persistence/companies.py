"""SQLAlchemy persistence for company membership and one-time invitations."""
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from .models import Account, Company, Invitation, Membership
from .access import SqlCompanyAccess, lock_account


class SqlCompanies(SqlCompanyAccess):
    def lock(self, actor):
        lock_account(self.db, actor.id)

    def legacy_username_exists(self, username):
        return self.db.scalar(select(Account.id).where(
            Account.subject.is_(None), Account.legacy_username == username,
        )) is not None

    def create(self, owner_id, name):
        self.db.add(Company(owner_id=owner_id, name=name))
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            return False
        return True

    def rename(self, company_id, name):
        self.db.execute(update(Company).where(Company.id == company_id).values(name=name))
        self.db.commit()

    def team(self, company_id, now):
        members = self.db.execute(
            select(Account.id, Account.username).join(Membership).where(Membership.company_id == company_id)
            .order_by(Account.username, Account.id)
        )
        invitations = self.db.scalars(select(Invitation).where(
            Invitation.company_id == company_id, Invitation.redeemed_at.is_(None), Invitation.expires_at > now,
        ).order_by(Invitation.id.desc()))
        return {
            "members": [{"id": account_id, "username": username} for account_id, username in members],
            "invitations": [{"id": invitation.id, "expires_at": invitation.expires_at} for invitation in invitations],
        }

    def invite(self, company_id, digest, expires_at):
        self.db.add(Invitation(company_id=company_id, digest=digest, expires_at=expires_at))
        self.db.commit()

    def cancel_invite(self, company_id, invite_id, now):
        changed = self.db.execute(update(Invitation).where(
            Invitation.id == invite_id, Invitation.company_id == company_id, Invitation.redeemed_at.is_(None),
        ).values(expires_at=now))
        self.db.commit()
        return bool(changed.rowcount)

    def redeem(self, actor_id, digest, now):
        company_id = self.db.execute(update(Invitation).where(
            Invitation.digest == digest, Invitation.expires_at > now, Invitation.redeemed_at.is_(None),
        ).values(redeemed_at=now).returning(Invitation.company_id)).scalar_one_or_none()
        if company_id is None:
            return False
        self.db.add(Membership(company_id=company_id, account_id=actor_id))
        self.db.commit()
        return True

    def remove_member(self, company_id, member_id):
        member = self.db.get(Membership, member_id)
        if member is None or member.company_id != company_id:
            return False
        self.db.delete(member)
        self.db.commit()
        return True
