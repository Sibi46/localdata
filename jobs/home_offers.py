"""Small, genuine owner-posted offer previews for the home page."""
from django.db.models import Q
from django.utils import timezone
from .models import LocalOffer
from .cities import selected_city, city_order
from .account import selected_area


def home_offers(request):
    today=timezone.localdate()
    day=('Mon','Tue','Wed','Thu','Fri','Sat','Sun')[today.weekday()]
    offers=LocalOffer.objects.filter(is_active=True,owner__is_active=True,
        owner__company__isnull=False).exclude(owner__company__company_name='').filter(
        Q(valid_until__isnull=True)|Q(valid_until__gte=today)).filter(
        Q(valid_days='')|Q(valid_days__icontains=day)).select_related('owner','owner__company').order_by('-created_at','-pk')
    area=selected_area(request)
    if area:
        offers=offers.filter(owner__pincode=area)
    offers=city_order(offers,selected_city(request),'owner__city','owner__pincode')
    pool=list(offers[:60])
    result=[]
    ranks=sorted({getattr(offer,'_city_rank',0) for offer in pool})
    for rank in ranks:
        seen=set();extra=[]
        for offer in pool:
            if getattr(offer,'_city_rank',0)!=rank:continue
            if offer.owner_id not in seen:
                result.append(offer);seen.add(offer.owner_id)
            else:extra.append(offer)
        result.extend(extra)
    return result[:6]
