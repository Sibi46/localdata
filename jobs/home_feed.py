"""Bounded public home previews; product and shop pages retain their login gate."""
from django.core import signing
from django.db.models import Max
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from .account import selected_area
from .cities import selected_city, city_order
from .home_shop_preview import nearby_shops, with_product_previews
from .models import CompanyProfile
from .shop import public_products

SALT='localfrom-home-feed-v1'
PRODUCTS=6
SHOPS=4


def ids(value):
    values=[]
    for token in value.split(',')[:32]:
        if token.isascii() and token.isdigit() and 0<int(token)<2**63:
            values.append(int(token))
    return values


@never_cache
@require_GET
def feed(request):
    city=selected_city(request)
    area=selected_area(request)
    products=public_products()
    shops=CompanyProfile.objects.filter(user__is_active=True).exclude(company_name='').select_related('user')
    if area:
        products=products.filter(shop__user__pincode=area)
        shops=shops.filter(user__pincode=area)
    token=request.GET.get('cursor','')
    if len(token)>5000:
        return JsonResponse({'error':'Reload this page to continue.'},status=400)
    if token:
        try:
            state=signing.loads(token,salt=SALT,max_age=7200)
            if state['city']!=city or state['area']!=area:
                raise ValueError
            if not 0<=state['p']<=10000 or not 0<=state['s']<=10000:
                raise ValueError
        except (signing.BadSignature,KeyError,TypeError,ValueError):
            return JsonResponse({'error':'Reload this page to continue.'},status=400)
    else:
        state={'city':city,'area':area,'p':0,'s':0,
            'skip_p':ids(request.GET.get('skip_products','')),'skip_s':ids(request.GET.get('skip_shops','')),
            'max_p':products.aggregate(value=Max('pk'))['value'] or 0,
            'max_s':shops.aggregate(value=Max('pk'))['value'] or 0}
    products=city_order(products.filter(pk__lte=state['max_p']).exclude(pk__in=state['skip_p']).order_by('-pk'),city,'shop__user__city','shop__user__pincode')
    shops=city_order(nearby_shops(shops.filter(pk__lte=state['max_s']).exclude(pk__in=state['skip_s'])),city)
    product_rows=list(products[state['p']:state['p']+PRODUCTS+1])
    shop_rows=list(shops[state['s']:state['s']+SHOPS+1])
    more_products=len(product_rows)>PRODUCTS
    more_shops=len(shop_rows)>SHOPS
    product_rows=product_rows[:PRODUCTS]
    shop_rows=with_product_previews(shop_rows[:SHOPS])
    html=render_to_string('includes/home_feed_batch.html',{'feed_products':product_rows,'feed_shops':shop_rows},request=request)
    state['p']+=len(product_rows)
    state['s']+=len(shop_rows)
    return JsonResponse({'html':html,'has_more':more_products or more_shops,'has_more_shops':more_shops,
        'cursor':signing.dumps(state,salt=SALT,compress=True) if more_products or more_shops else '',
        'product_ids':[p.pk for p in product_rows],'shop_ids':[s.pk for s in shop_rows]})
