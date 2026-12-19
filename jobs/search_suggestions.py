"""Bounded, signed-in autocomplete using the same active area as discovery."""
from urllib.parse import urlencode
from django.contrib.auth.decorators import login_required
from django.db.models import Case, IntegerField, Value, When
from django.http import JsonResponse
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from .account import selected_area
from .models import CompanyProfile
from .shop import public_products


@never_cache
@login_required
@require_GET
def suggestions(request):
    query = ' '.join(request.GET.get('q', '').split())[:80]
    if len(query) < 2:
        return JsonResponse({'items': []})
    products = public_products().filter(name__icontains=query)
    from .shop_membership import public_shops
    shops = public_shops(CompanyProfile.objects.filter(user__is_active=True, company_name__icontains=query).exclude(company_name=''))
    area = selected_area(request)
    if area:
        products = products.filter(shop__user__pincode=area)
        shops = shops.filter(user__pincode=area)
    products = products.annotate(match_rank=Case(When(name__istartswith=query, then=Value(0)),
        default=Value(1), output_field=IntegerField())).order_by('match_rank', 'name', 'pk')
    items, seen = [], set()
    for name in products.values_list('name', flat=True)[:40]:
        key = name.strip().casefold()
        if key in seen:
            continue
        seen.add(key)
        items.append({'label': name, 'kind': 'Product', 'url': reverse('product_list')+'?'+urlencode({'q': name})})
        if len(items) == 5:
            break
    shops = shops.annotate(match_rank=Case(When(company_name__istartswith=query, then=Value(0)),
        default=Value(1), output_field=IntegerField())).order_by('match_rank', 'company_name', 'pk')
    items += [{'label': shop.company_name, 'kind': 'Shop', 'url': shop.get_absolute_url()} for shop in shops[:3]]
    return JsonResponse({'items': items})
