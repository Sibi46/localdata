"""Validate product references against conversation participants on the server."""
from django.shortcuts import get_object_or_404
from .models import Product


def referenced_product(value, participant_ids):
    if not value or not str(value).isascii() or not str(value).isdigit() or len(str(value)) > 18:
        from django.http import Http404
        raise Http404()
    return get_object_or_404(Product.objects.select_related('shop', 'shop__user'),
        pk=value, shop__user_id__in=participant_ids, is_active=True, shop__user__is_active=True)
