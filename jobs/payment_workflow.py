"""Idempotent settlement and reviewed, time-bounded promotion fulfilment."""
from datetime import timedelta
from django import forms
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import CompanyProfile, Product, LocalOffer, AdPost, PromotionPayment


class TargetsForm(forms.Form):
    plan = forms.ChoiceField(choices=[])
    products = forms.ModelMultipleChoiceField(queryset=Product.objects.none(), required=False)
    offer = forms.ModelChoiceField(queryset=LocalOffer.objects.none(), required=False)
    ad = forms.ModelChoiceField(queryset=AdPost.objects.none(), required=False)

    def __init__(self, *args, user, plans, **kwargs):
        super().__init__(*args, **kwargs)
        self.company = CompanyProfile.objects.filter(user=user).first()
        self.fields['plan'].choices = [(key, f'{label} - INR {amount//100} / '+('3 months' if key=='membership' else '30 days')) for key,(label,amount) in plans.items() if key!='membership' or not self.company or self.company.membership_required]
        self.fields['products'].queryset = Product.objects.filter(shop__user=user, is_active=True)
        self.fields['offer'].queryset = LocalOffer.objects.filter(owner=user, is_active=True)
        self.fields['ad'].label='Your ad application'
        self.fields['ad'].empty_label='Select your ad'
        self.fields['ad'].label_from_instance=lambda ad: ad.title or ad.company_name
        self.fields['ad'].queryset = AdPost.objects.filter(user=user).exclude(status='rejected')

    def clean(self):
        data = super().clean()
        plan = data.get('plan')
        if not self.company:
            raise forms.ValidationError('Create your shop before buying a promotion.')
        products = data.get('products', [])
        from .shop_membership import can_promote
        from django.conf import settings
        if plan != 'membership' and settings.SHOP_MEMBERSHIP_ENFORCED and not can_promote(self.company, settings.RAZORPAY_KEY_ID.startswith('rzp_test_')):
            raise forms.ValidationError('Activate or renew your shop plan before buying promotions.')
        expected = 3 if plan == 'combo' else 1 if plan == 'product' else 0
        if len(products) != expected:
            self.add_error('products', f'Select exactly {expected} products for this plan.')
        if bool(data.get('offer')) != (plan in ('offer','combo')):
            self.add_error('offer', 'Select one offer only for an offer or combo plan.')
        if bool(data.get('ad')) != (plan in ('home_ad','product_ad')):
            self.add_error('ad', 'Select your ad application only for a banner plan.')
        ad=data.get('ad')
        if ad and ad.paid_promotions.filter(status__in=['paid','active']).filter(Q(ends_at__isnull=True)|Q(ends_at__gt=timezone.now())).exists():
            self.add_error('ad','This ad already has a paid request. Check My payments before paying again.')
        return data


def record_capture(order_id, payment, *, user=None):
    """Only a fetched provider payment or an authenticated webhook calls this."""
    with transaction.atomic():
        record = PromotionPayment.objects.select_for_update().get(order_id=order_id)
        if user is not None and record.user_id != user.pk:
            raise ValueError('Wrong owner.')
        if (payment.get('order_id') != record.order_id or payment.get('amount') != record.amount
                or payment.get('currency') != record.currency or not payment.get('id')):
            raise ValueError('Payment does not match order.')
        if record.payment_id and record.payment_id != payment['id']:
            raise ValueError('Conflicting payment.')
        if payment.get('status') != 'captured':
            return record
        if record.status in ('created','creating','failed'):
            record.status = 'paid'
            record.payment_id = payment['id']
            record.paid_at = timezone.now()
            record.save(update_fields=['status','payment_id','paid_at'])
            if record.plan == 'membership' and record.company_id:
                from .shop_membership import activate
                activate(record)
        return record


def approve(record, admin):
    # Caller holds the order row lock. Never activate test purchases on live records.
    if record.status != 'paid':
        raise ValueError('Only captured, unreviewed payments can be approved.')
    if not record.company_id or not record.user_id or not record.user.is_active:
        raise ValueError('Shop is missing or inactive. Reject and refund this payment.')
    if record.plan != 'membership':
        from .shop_membership import can_promote
        from django.conf import settings
        if settings.SHOP_MEMBERSHIP_ENFORCED and not can_promote(record.company, record.is_test):
            raise ValueError('Shop membership is inactive. Renew it before approving a promotion.')
    products = list(record.products.all())
    if any(p.shop_id != record.company_id or not p.is_active for p in products):
        raise ValueError('Selected products changed or are inactive.')
    if record.plan in ('product','combo') and len(products) != (3 if record.plan=='combo' else 1):
        raise ValueError('Selected products are missing.')
    if record.plan in ('offer','combo') and (not record.offer_id or record.offer.owner_id != record.user_id or not record.offer.is_active
            or (record.offer.valid_until and record.offer.valid_until < timezone.localdate())):
        raise ValueError('Selected offer is missing, expired or inactive.')
    now = timezone.now()
    if record.plan in ('home_ad','product_ad'):
        ad = AdPost.objects.select_for_update().filter(pk=record.ad_id, user_id=record.user_id).first()
        if not ad or not ad.creative_image:
            raise ValueError('Upload the final banner creative in Ad applications first.')
        if not record.is_test:
            if ad.paid_promotions.filter(status='active',ends_at__gt=now).exclude(pk=record.pk).exists():
                raise ValueError('This banner already has an active paid promotion.')
            ad.placement = 'home' if record.plan == 'home_ad' else 'products'
            ad.status = 'approved'
            ad.starts_at = timezone.localdate()
            ad.expires_at = ad.starts_at + timedelta(days=29)
            ad.approved_at = now
            ad.requested_days = 30
            ad.save(update_fields=['placement','status','starts_at','expires_at','approved_at','requested_days'])
    record.status = 'active'
    record.starts_at = now
    record.ends_at = now + timedelta(days=30)
    record.reviewed_by = admin
    record.save(update_fields=['status','starts_at','ends_at','reviewed_by'])


def sponsored(records):
    """Live approved purchases only; expiration is enforced on every query."""
    from django.db.models import Exists, OuterRef, Case, When, Value, CharField
    from django.db.models.functions import MD5, Concat, Cast
    now = timezone.now()
    key = {'CompanyProfile':'company_id','Product':'products__pk','LocalOffer':'offer_id'}.get(records.model.__name__)
    if not key:
        return records
    active = PromotionPayment.objects.filter(status='active',is_test=False,starts_at__lte=now,ends_at__gt=now,user__is_active=True)
    if key == 'company_id':
        active = active.filter(plan__in=['shop','combo'])
    active = active.filter(**{key:OuterRef('pk')})
    fallback=records.query.order_by or records.model._meta.ordering or ('pk',)
    return records.annotate(is_sponsored=Exists(active)).annotate(
        _promotion_rotation=Case(When(is_sponsored=True,then=MD5(Concat(Cast('pk',CharField()),Value(now.strftime('%Y%m%d%H'))))),
            default=Value(''),output_field=CharField())
    ).order_by('-is_sponsored','_promotion_rotation',*fallback)


def record_refund(record, payment):
    if payment.get('id') != record.payment_id or payment.get('order_id') != record.order_id:
        raise ValueError('Refund payment mismatch.')
    if int(payment.get('amount_refunded',0)) >= record.amount:
        record.status = 'refunded'
        record.save(update_fields=['status'])
        if record.ad_id and not record.is_test:
            AdPost.objects.filter(pk=record.ad_id).update(status='removed')
