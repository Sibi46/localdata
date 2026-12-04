from django.test import TestCase
from django.urls import reverse
from .home_shop_preview import with_product_previews
from .models import CompanyProfile, Product, User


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
            for product in shop.preview_products:
                self.assertContains(response, product.get_absolute_url())

    def test_empty_shop_is_shown_without_borrowing_other_shop_products(self):
        self.second.products.all().delete()
        self.client.force_login(self.viewer)
        response = self.client.get('/')
        self.assertContains(response, 'Products coming soon')
        second = next(s for s in response.context['business_logos'] if s.pk == self.second.pk)
        self.assertEqual(second.preview_products, [])
