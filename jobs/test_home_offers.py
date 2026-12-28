from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from .models import User,CompanyProfile,LocalOffer


class HomeOfferCardsTests(TestCase):
    def setUp(self):
        self.owners=[]
        for n,city in enumerate(['Vandavasi','Tindivanam','Cheyyar']):
            owner=User.objects.create_user('hero-offer-'+str(n),city=city,pincode='604408' if n==0 else '600001')
            CompanyProfile.objects.create(user=owner,company_name='Offer shop '+str(n))
            self.owners.append(owner)

    def offer(self,n=0,**kwargs):
        data=dict(owner=self.owners[n],business_name='Offer shop '+str(n),title='Selected dresses',discount_text='20% OFF',is_active=True)
        data.update(kwargs)
        return LocalOffer.objects.create(**data)

    def test_real_active_offers_and_original_photos(self):
        live=self.offer(valid_until=timezone.localdate())
        self.offer(title='Expired',valid_until=timezone.localdate()-timedelta(days=1))
        self.offer(title='Hidden',is_active=False)
        self.owners[1].is_active=False;self.owners[1].save(update_fields=['is_active'])
        self.offer(1,title='Inactive owner')
        response=self.client.get('/')
        self.assertEqual([o.pk for o in response.context['home_shop_offers']],[live.pk])
        self.assertContains(response,'20% OFF')
        self.assertContains(response,reverse('offer_store',args=[live.pk]))
        self.assertContains(response,'data-product-photo')
        self.assertNotContains(response,'Discover local<br>favourites.')
        self.assertContains(response,'home-promotion-prices')
        self.assertEqual(response.context['home_promotion_prices'], [('Shop promotion',299),('Product promotion',99),('Offer promotion',79)])
        self.assertNotContains(response,'Expired')
        self.assertNotContains(response,'Inactive owner')

    def test_city_priority_and_bounded_results(self):
        local=self.offer(1)
        fallback=self.offer(0)
        other=self.offer(2)
        self.client.post(reverse('city_select'),{'city':'Tindivanam'})
        offers=self.client.get('/').context['home_shop_offers']
        self.assertEqual([o.pk for o in offers],[local.pk,fallback.pk,other.pk])
        for n in range(10):self.offer(1,title='More '+str(n))
        self.assertEqual(len(self.client.get('/').context['home_shop_offers']),6)

    def test_empty_offers_never_invents_a_discount(self):
        response=self.client.get('/')
        self.assertEqual(response.context['home_shop_offers'],[])
        self.assertContains(response,'Explore local shops')
        self.assertNotContains(response,'data-home-offer-slide')
        self.assertContains(response,'data-product-photo')

    def test_recurring_days_and_anonymous_owner_excluded(self):
        day=timezone.localdate().weekday()
        names=['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
        today=self.offer(valid_days=names[day])
        self.offer(title='Other day',valid_days=names[(day+1)%7])
        LocalOffer.objects.create(business_name='No owner',title='Unowned',discount_text='99% OFF')
        self.assertEqual([o.pk for o in self.client.get('/').context['home_shop_offers']],[today.pk])

    def test_uploaded_image_and_different_shops_before_repeats(self):
        first=self.offer(0,image='offers/poster.jpg')
        self.offer(0,title='Same shop second offer')
        other=self.offer(1)
        response=self.client.get('/')
        offers=response.context['home_shop_offers']
        self.assertEqual(len({o.owner_id for o in offers[:2]}),2)
        self.assertContains(response,'class="home-offer-image"')
        self.assertContains(response,first.image.url)
        self.assertContains(response,reverse('offer_store',args=[other.pk]))
