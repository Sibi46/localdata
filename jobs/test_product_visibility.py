from django.test import Client, TestCase
from django.urls import reverse
from .models import CompanyProfile, Product, User


class ProductVisibilityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('visibility-owner', user_type='shop', pincode='604408')
        cls.other = User.objects.create_user('visibility-other', user_type='shop', pincode='604408')
        cls.viewer = User.objects.create_user('visibility-viewer', pincode='604408')
        cls.shop = CompanyProfile.objects.create(user=cls.owner, company_name='Visibility shop')
        CompanyProfile.objects.create(user=cls.other, company_name='Other shop')
        cls.product = Product.objects.create(shop=cls.shop, name='Visibility product', image='products/test.jpg')

    def test_off_hides_from_home_catalog_shop_and_detail_then_on_restores(self):
        url = reverse('product_visibility', args=[self.product.pk])
        for state in ('0', '1'):
            self.client.force_login(self.owner)
            for _ in range(2):
                self.assertEqual(self.client.post(url, {'is_active': state}).status_code, 302)
            self.product.refresh_from_db()
            self.assertEqual(self.product.is_active, state == '1')
            self.assertEqual(Product.objects.filter(shop=self.shop).count(), 1)
            dashboard = self.client.get(reverse('employer_dashboard'))
            self.assertContains(dashboard, url)
            self.assertContains(dashboard, 'aria-checked="true"' if state == '1' else 'aria-checked="false"')
            self.client.force_login(self.viewer)
            for path, key in [('/', 'home_products'), ('/products/', 'products'),
                              (self.shop.get_absolute_url(), 'products')]:
                page = self.client.get(path)
                self.assertEqual(self.product.pk in [p.pk for p in page.context[key]], state == '1')
            self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code, 200 if state == '1' else 404)
            nearby = self.client.get('/').context['business_logos']
            self.assertEqual(any(p.pk == self.product.pk for s in nearby for p in s.preview_products), state == '1')

    def test_post_only_owner_only_valid_state_and_csrf(self):
        url = reverse('product_visibility', args=[self.product.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url, {'is_active': '0'}).status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {'is_active': 'invalid'}).status_code, 400)
        secure = Client(enforce_csrf_checks=True)
        secure.force_login(self.owner)
        self.assertEqual(secure.post(url, {'is_active': '0'}).status_code, 403)
        self.product.refresh_from_db()
        self.assertTrue(self.product.is_active)
