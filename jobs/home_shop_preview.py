"""Fetch at most three active products per nearby shop in one bounded prefetch."""
from django.db.models import Prefetch
from .shop import public_products


def with_product_previews(shops):
    return shops.prefetch_related(Prefetch('products',
        queryset=public_products().order_by('?')[:3], to_attr='preview_products'))
