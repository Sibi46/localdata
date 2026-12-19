"""Category-specific presentation and a mixed, locally filtered home selection."""
from django.db.models import Q

JEWELLERY_TERMS = ('jewel', 'jewelry', 'நகை')
JEWELLERY_NAMES = ('necklace', 'earring', 'bangle', 'anklet', 'pendant', 'bracelet')
WOMEN_TERMS = ('women', 'ladies', 'saree', 'sari', 'kurti', 'churidar', 'salwar', 'dress')


def category_query(terms):
    query = Q(pk__in=[])
    for term in terms:
        query |= Q(category__icontains=term)
    return query


def jewellery_query():
    query = category_query(JEWELLERY_TERMS)
    for term in JEWELLERY_NAMES:
        query |= Q(name__icontains=term)
    # A mixed-category shop must not make all its products jewellery.
    query |= Q(category='', shop__industry__iexact='Jewellery')
    query |= Q(category='', shop__industry__iexact='Jewelry')
    return query


def is_jewellery(product):
    category = (product.category or '').casefold()
    name = (product.name or '').casefold()
    return (any(term in category for term in JEWELLERY_TERMS)
        or any(term in name for term in JEWELLERY_NAMES)
        or (not category and product.shop.industry.casefold() in {'jewellery', 'jewelry'}))


def home_selection(products):
    """Prefer four jewellery and two womenswear, retaining other available items."""
    from .payment_workflow import sponsored
    promoted = list(sponsored(products).filter(is_sponsored=True).order_by('?')[:8])
    products = products.exclude(pk__in=[p.pk for p in promoted])
    jewellery = jewellery_query()
    women = category_query(WOMEN_TERMS)
    for term in WOMEN_TERMS:
        women |= Q(name__icontains=term)
    chosen = list(products.filter(jewellery).order_by('?')[:4])
    chosen += list(products.filter(women).exclude(jewellery).exclude(pk__in=[item.pk for item in chosen]).order_by('?')[:2])
    chosen += list(products.exclude(jewellery | women).order_by('?')[:max(0, 8-len(chosen))])
    if len(chosen) < 8:
        chosen += list(products.exclude(pk__in=[item.pk for item in chosen]).order_by('?')[:8-len(chosen)])
    return (promoted + chosen)[:8]
