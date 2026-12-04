"""Bounded product previews and live offer indicators for nearby shops."""
from django.db.models import Exists, OuterRef, Prefetch, Q
from django.utils import timezone
from .models import LocalOffer
from .shop import public_products
from .shop_controls import ordered_shops


def nearby_shops(shops):
    products = public_products().filter(shop_id=OuterRef('pk'))
    offers = LocalOffer.objects.filter(owner_id=OuterRef('user_id'),
        business_name=OuterRef('company_name'), is_active=True).filter(
        Q(valid_until__isnull=True) | Q(valid_until__gte=timezone.localdate()))
    shops = ordered_shops(shops.annotate(has_products=Exists(products),
        has_live_offers=Exists(offers)), ['-pk'])
    return shops.order_by('-has_products', *shops.query.order_by)


def with_product_previews(shops):
    return shops.prefetch_related(Prefetch('products',
        queryset=public_products().order_by('?')[:3], to_attr='preview_products'))
