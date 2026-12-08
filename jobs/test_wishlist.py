from django.test import Client, TestCase
from django.urls import reverse
from .models import CompanyProfile, Product, ProductWishlist, User


class WishlistTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('wish-owner', user_type='shop')
        cls.shop = CompanyProfile.objects.create(user=cls.owner, company_name='Wish shop')
        cls.product = Product.objects.create(shop=cls.shop, name='Wish product', image='products/test.png')
        cls.first = User.objects.create_user('wish-first')
        cls.second = User.objects.create_user('wish-second')

    def test_save_is_idempotent_private_and_shared_across_pages(self):
        self.client.force_login(self.first)
        url = reverse('wishlist_update', args=[self.product.pk])
        for _ in range(2):
            response = self.client.post(url, {'saved':'1'}, HTTP_ACCEPT='application/json')
            self.assertEqual(response.json(), {'product':self.product.pk,'saved':True})
        self.assertEqual(ProductWishlist.objects.count(), 1)
        self.assertContains(self.client.get(reverse('wishlist')), 'Wish product')
        for path in ['/products/', '/', self.product.get_absolute_url(), self.shop.get_absolute_url()]:
            self.assertContains(self.client.get(path), 'aria-pressed="true"')
        self.client.force_login(self.second)
        self.assertNotContains(self.client.get(reverse('wishlist')), 'Wish product')
        self.assertNotContains(self.client.get('/products/'), 'aria-pressed="true"')
        self.client.post(url, {'saved':'0'})
        self.assertEqual(ProductWishlist.objects.count(), 1)
        self.client.force_login(self.first)
        for _ in range(2):
            self.assertEqual(self.client.post(url, {'saved':'0'}).status_code, 302)
        self.assertFalse(ProductWishlist.objects.exists())

    def test_hidden_inactive_and_deleted_products(self):
        self.client.force_login(self.first)
        url = reverse('wishlist_update', args=[self.product.pk])
        self.client.post(url, {'saved':'1'})
        Product.objects.filter(pk=self.product.pk).update(is_active=False)
        self.assertNotContains(self.client.get(reverse('wishlist')), 'Wish product')
        self.assertEqual(self.client.post(url, {'saved':'1'}).status_code, 404)
        self.assertEqual(self.client.post(url, {'saved':'0'}).status_code, 302)
        Product.objects.filter(pk=self.product.pk).update(is_active=True)
        self.client.post(url, {'saved':'1'})
        User.objects.filter(pk=self.owner.pk).update(is_active=False)
        self.assertNotContains(self.client.get(reverse('wishlist')), 'Wish product')
        self.product.delete()
        self.assertFalse(ProductWishlist.objects.exists())

    def test_login_post_csrf_and_safe_redirect(self):
        url = reverse('wishlist_update', args=[self.product.pk])
        self.assertEqual(self.client.get(reverse('wishlist')).status_code, 302)
        self.assertEqual(self.client.post(url, {'saved':'1'}).status_code, 302)
        self.assertFalse(ProductWishlist.objects.exists())
        self.client.force_login(self.first)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {'saved':'bad'}).status_code, 400)
        secure = Client(enforce_csrf_checks=True); secure.force_login(self.first)
        self.assertEqual(secure.post(url, {'saved':'1'}).status_code, 403)
        response = self.client.post(url, {'saved':'1', 'next':'https://example.com/'})
        self.assertEqual(response.url, '/wishlist/')
