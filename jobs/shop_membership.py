"""Three-calendar-month shop access, independent of optional 30-day promotions."""
import calendar
from django.conf import settings
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from .models import CompanyProfile, PromotionPayment, User


def active_memberships():
    now=timezone.now()
    return PromotionPayment.objects.filter(plan='membership',status='active',is_test=False,
        starts_at__lte=now,ends_at__gt=now)


def public_shops(records=None):
    if records is None:
        records=CompanyProfile.objects.all()
    if not settings.SHOP_MEMBERSHIP_ENFORCED:
        return records
    active=active_memberships().filter(company_id=OuterRef('pk'))
    return records.alias(_membership_live=Exists(active)).filter(Q(membership_required=False)|Q(_membership_live=True))


def public_records(records):
    if not settings.SHOP_MEMBERSHIP_ENFORCED:
        return records
    model=records.model.__name__
    shops=public_shops()
    if model=='CompanyProfile':
        return public_shops(records)
    if model=='Product':
        return records.filter(shop__in=shops)
    if model=='LocalOffer':
        return records.filter(Q(owner__isnull=True)|Q(owner__company__in=shops))
    if model=='AdPost':
        return records.filter(user__company__in=shops)
    return records


def is_visible(company):
    return bool(company and public_shops().filter(pk=company.pk).exists())


def setup_pending(company):
    """A persisted draft is not a completed shop registration.

    Existing free shops and previously paid (including expired) shops retain
    owner management. Test captures only unlock the test-mode owner flow.
    """
    if not company or not settings.SHOP_MEMBERSHIP_ENFORCED or not company.membership_required:
        return False
    paid=company.paid_promotions.filter(plan='membership',paid_at__isnull=False)
    if not settings.RAZORPAY_KEY_ID.startswith('rzp_test_'):
        paid=paid.filter(is_test=False)
    return not paid.exists()


def add_months(moment, months=3):
    # Calendar months: Jan 31 -> Apr 30, not a fixed 90-day approximation.
    local=timezone.localtime(moment)
    month=local.month-1+months
    year=local.year+month//12
    month=month%12+1
    return local.replace(year=year,month=month,day=min(local.day,calendar.monthrange(year,month)[1]))


def activate(record):
    # record row is locked by capture; company serializes simultaneous renewals.
    company=CompanyProfile.objects.select_for_update().get(pk=record.company_id)
    latest=PromotionPayment.objects.filter(company=company,plan='membership',status='active',
        is_test=record.is_test).exclude(pk=record.pk).order_by('-ends_at').first()
    now=timezone.now()
    record.starts_at=max(now,latest.ends_at) if latest and latest.ends_at else now
    record.ends_at=add_months(record.starts_at)
    record.status='active'
    record.save(update_fields=['status','starts_at','ends_at'])
    if not record.is_test:
        User.objects.filter(pk=company.user_id,admin_role='',is_staff=False,is_superuser=False).update(user_type='shop')


def summary(company):
    latest=company.paid_promotions.filter(plan='membership',status='active',is_test=False).order_by('-ends_at').first()
    return {'pending':setup_pending(company),'visible':is_visible(company),'required':company.membership_required,
            'expires':latest.ends_at if latest else None}


def can_promote(company, test_mode=False):
    if is_visible(company):
        return True
    if not company or not test_mode:
        return False
    now=timezone.now()
    return company.paid_promotions.filter(plan='membership',status='active',is_test=True,
        starts_at__lte=now,ends_at__gt=now).exists()
