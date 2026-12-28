"""Payment facts for admin shop cards; account enabled is a separate state."""
from django.db.models import Prefetch
from django.utils import timezone
from .models import PromotionPayment


def with_membership_payments(shops):
    return shops.prefetch_related(Prefetch('paid_promotions',
        queryset=PromotionPayment.objects.filter(plan='membership').order_by('-pk'),
        to_attr='membership_payments'))


def payment_status(shop):
    payments=getattr(shop,'membership_payments',None)
    if payments is None:
        payments=list(shop.paid_promotions.filter(plan='membership').order_by('-pk'))
    live=[payment for payment in payments if not payment.is_test]
    now=timezone.now()
    active=next((p for p in live if p.status=='active' and p.paid_at and p.starts_at and p.ends_at and p.starts_at<=now<p.ends_at),None)
    if active:
        return {'label':'Paid - Active','tone':'paid','payment':active}
    if not shop.membership_required:
        return {'label':'Free access','tone':'free','payment':None}
    captured=next((p for p in live if p.paid_at),None)
    if captured:
        if captured.status=='refunded':label='Refunded'
        elif captured.status=='rejected':label='Cancelled - refund review'
        elif captured.ends_at and captured.ends_at<=now:label='Paid - Expired'
        else:label='Paid - Check activation'
        return {'label':label,'tone':'expired','payment':captured}
    return {'label':'Payment pending','tone':'pending','payment':live[0] if live else None}
