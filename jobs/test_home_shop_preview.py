from django.test import TestCase
from django.urls import reverse
from .home_shop_preview import with_product_previews
from .models import CompanyProfile, LocalOffer, Product, User
from django.utils import timezone
from datetime import timedelta


class NearbyShopPreviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.viewer = User.objects.create_user('teal-viewer', pincode='604408')
        cls.owner = User.objects.create_user('teal-shop-one', user_type='shop', pincode='604408')
        cls.other_owner = User.objects.create_user('teal-shop-two', user_type='shop', pincode='604408')
        cls.remote_owner = User.objects.create_user('teal-shop-remote', user_type='shop', pincode='600001')
        cls.first = CompanyProfile.objects.create(user=cls.owner, company_name='Jewellery Shop', display_priority=1)
        cls.second = CompanyProfile.objects.create(user=cls.other_owner, company_name='Dress Shop')
        cls.remote = CompanyProfile.objects.create(user=cls.remote_owner, company_name='Remote Shop')
        for shop in [cls.first, cls.second, cls.remote]:
            for i in range(5):
                Product.objects.create(shop=shop, name=f'{shop.company_name} item {i}', price=None if i==0 else 100,
                                       image='products/example.jpg')
        Product.objects.create(shop=cls.first, name='Hidden item', is_active=False, image='products/example.jpg')

    def test_previews_are_limited_active_and_belong_to_each_shop(self):
        shops = list(with_product_previews(CompanyProfile.objects.all()))
        with self.assertNumQueries(0):
            for shop in shops:
                self.assertEqual(len(shop.preview_products), 3)
                self.assertEqual(len({p.pk for p in shop.preview_products}), 3)
                self.assertTrue(all(p.shop_id == shop.pk and p.is_active for p in shop.preview_products))

    def test_home_keeps_area_priority_and_real_product_links(self):
        self.client.force_login(self.viewer)
        response = self.client.get('/')
        shops = list(response.context['business_logos'])
        self.assertEqual(shops[0].pk, self.first.pk)
        self.assertEqual({s.pk for s in shops}, {self.first.pk, self.second.pk})
        self.assertNotContains(response, 'Remote Shop')
        self.assertNotContains(response, 'Hidden item')
        self.assertContains(response, 'home-shop-card', count=2)
        self.assertContains(response, 'home-teal.css')
        for shop in shops:
            for product in shop.preview_products[:2]:
                self.assertContains(response, product.get_absolute_url())

    def test_empty_shop_is_shown_without_borrowing_other_shop_products(self):
        self.second.products.all().delete()
        self.client.force_login(self.viewer)
        response = self.client.get('/')
        self.assertContains(response, 'Products coming soon')
        second = next(s for s in response.context['business_logos'] if s.pk == self.second.pk)
        self.assertEqual(second.preview_products, [])

    def test_admin_priority_precedes_automatic_product_order(self):
        self.first.products.update(is_active=False)
        self.client.force_login(self.viewer)
        shops = list(self.client.get('/').context['business_logos'])
        self.assertEqual([s.pk for s in shops], [self.first.pk, self.second.pk])

    def test_badge_only_for_active_unexpired_owned_shop_offer(self):
        offer = LocalOffer.objects.create(owner=self.owner, business_name=self.first.company_name,
            title='Weekend sale', discount_text='10% OFF')
        self.client.force_login(self.viewer)
        response = self.client.get('/')
        self.assertContains(response, 'home-shop-offer-badge', count=1)
        shops = list(response.context['business_logos'])
        self.assertTrue(shops[0].has_live_offers)
        self.assertFalse(shops[1].has_live_offers)
        offer.valid_until = timezone.localdate() - timedelta(days=1)
        offer.save()
        self.assertNotContains(self.client.get('/'), 'home-shop-offer-badge')
        offer.valid_until = None
        offer.is_active = False
        offer.save()
        self.assertNotContains(self.client.get('/'), 'home-shop-offer-badge')
        offer.is_active = True
        offer.business_name = 'Another merchant'
        offer.save()
        self.assertNotContains(self.client.get('/'), 'home-shop-offer-badge')

    def test_unranked_product_shops_precede_empty_shops(self):
        self.first.display_priority = 0
        self.first.save(update_fields=['display_priority'])
        self.second.products.update(is_active=False)
        self.client.force_login(self.viewer)
        shops = list(self.client.get('/').context['business_logos'])
        self.assertEqual([s.pk for s in shops], [self.first.pk, self.second.pk])

    def test_saved_admin_order_is_reflected_on_home(self):
        admin = User.objects.create_user('teal-admin', admin_role='super_admin')
        self.client.force_login(admin)
        response = self.client.post(reverse('admin_shop_order', args=[self.second.pk]),
                                    {'display_priority': 1})
        self.assertEqual(response.status_code, 302)
        self.client.post(reverse('admin_shop_order', args=[self.first.pk]),
                         {'display_priority': 2})
        self.client.force_login(self.viewer)
        shops = list(self.client.get('/').context['business_logos'])
        self.assertEqual([s.pk for s in shops], [self.second.pk, self.first.pk])
