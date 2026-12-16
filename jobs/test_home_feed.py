from django.test import TestCase
from django.urls import reverse
from .models import User, CompanyProfile, Product


class HomeFeedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.shops=[]
        cls.products=[]
        for n in range(12):
            owner=User.objects.create_user('feed-owner-'+str(n),city='Tindivanam' if n<2 else 'Vandavasi',phone='9876501234' if n==0 else '')
            shop=CompanyProfile.objects.create(user=owner,company_name='Feed shop '+str(n))
            cls.shops.append(shop)
            for i in range(3):
                cls.products.append(Product.objects.create(shop=shop,name='Product '+str(n)+'-'+str(i),image='products/example.jpg',price=100))
        cls.hidden=Product.objects.create(shop=cls.shops[0],name='Hidden feed product',image='products/example.jpg',is_active=False)
        cls.shops[-1].user.is_active=False
        cls.shops[-1].user.save(update_fields=['is_active'])

    def test_guest_preview_is_public_but_details_require_account(self):
        response=self.client.get(reverse('home_feed'))
        self.assertEqual(response.status_code,200)
        data=response.json()
        self.assertLessEqual(len(data['product_ids']),6)
        self.assertLessEqual(len(data['shop_ids']),4)
        self.assertNotIn(self.hidden.pk,data['product_ids'])
        self.assertNotIn('9876501234',data['html'])
        self.assertNotIn(self.shops[-1].pk,data['shop_ids'])
        self.assertIn('no-store',response['Cache-Control'])
        for url in [self.products[0].get_absolute_url(),self.shops[0].get_absolute_url()]:
            self.assertTrue(self.client.get(url).url.startswith('/register/?next='))

    def test_pages_exclude_initial_cards_and_do_not_repeat(self):
        root=self.client.get('/')
        initial_products={p.pk for p in root.context['home_products']}
        initial_shops={s.pk for s in list(root.context['business_logos'])[:6]}
        products=set(initial_products);shops=set(initial_shops)
        query={'skip_products':','.join(map(str,products)),'skip_shops':','.join(map(str,shops))}
        for page in range(20):
            data=self.client.get(reverse('home_feed'),query).json()
            self.assertFalse(products.intersection(data['product_ids']))
            self.assertFalse(shops.intersection(data['shop_ids']))
            products.update(data['product_ids']);shops.update(data['shop_ids'])
            if not data['has_more']:break
            query={'cursor':data['cursor']}
        else:self.fail('Feed did not finish')
        self.assertEqual(products,set(Product.objects.filter(is_active=True,shop__user__is_active=True).values_list('pk',flat=True)))
        self.assertEqual(shops,{s.pk for s in self.shops[:-1]})

    def test_city_order_and_invalid_or_changed_city_cursor(self):
        self.client.post(reverse('city_select'),{'city':'Tindivanam'})
        data=self.client.get(reverse('home_feed')).json()
        self.assertEqual(set(data['product_ids']),{p.pk for p in self.products if p.shop_id in [s.pk for s in self.shops[:2]]})
        self.assertEqual(set(data['shop_ids'][:2]),{s.pk for s in self.shops[:2]})
        self.assertEqual(self.client.get(reverse('home_feed'),{'cursor':data['cursor']+'bad'}).status_code,400)
        self.client.post(reverse('city_select'),{'city':'Cheyyar'})
        self.assertEqual(self.client.get(reverse('home_feed'),{'cursor':data['cursor']}).status_code,400)

    def test_initial_home_shows_view_more_and_feed_controls(self):
        response=self.client.get('/')
        self.assertContains(response,'data-home-more-shops')
        self.assertContains(response,'data-home-feed-sentinel')
        self.assertEqual(self.client.post(reverse('home_feed')).status_code,405)
