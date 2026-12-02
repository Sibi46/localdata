from django.test import TestCase
from django.urls import reverse
from .models import CompanyProfile, Product, User


class SearchSuggestionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user('suggest-member', pincode='604408')
        owner = User.objects.create_user('suggest-owner', pincode='604408', user_type='shop')
        cls.shop = CompanyProfile.objects.create(user=owner, company_name='Shanthi Clothing')
        cls.outside = User.objects.create_user('suggest-outside', pincode='600001', user_type='shop')
        cls.remote = CompanyProfile.objects.create(user=cls.outside, company_name='Shirt Remote Store')
        for name in ['Shirt', 'Shirt', 'Shirt cotton', 'Dishwasher', 'Shirt formal', 'Shirt party', 'Shirt casual', 'Shirt linen']:
            Product.objects.create(shop=cls.shop, name=name, image='products/test.jpg')
        Product.objects.create(shop=cls.shop, name='Shirt hidden', image='products/test.jpg', is_active=False)
        Product.objects.create(shop=cls.remote, name='Shirt outside area', image='products/test.jpg')

    def items(self, **params):
        self.client.force_login(self.member)
        return self.client.get(reverse('search_suggestions'), params).json()['items']

    def test_sh_suggests_shirt_deduplicates_and_prioritizes_prefix(self):
        items = self.items(q='sh')
        self.assertEqual(items[0]['label'], 'Shirt')
        self.assertEqual(sum(item['label'] == 'Shirt' for item in items), 1)
        self.assertLessEqual(len(items), 8)
        self.assertTrue(any(item['label'] == 'Shanthi Clothing' and item['kind'] == 'Shop' for item in items))
        self.assertTrue(items[0]['url'].startswith('/products/?q='))
        for name in ['Shirt hidden', 'Shirt outside area', 'Shirt Remote Store']:
            self.assertFalse(any(item['label'] == name for item in items))

    def test_short_query_empty_and_explicit_all_areas(self):
        self.assertEqual(self.items(q='s'), [])
        self.assertEqual(self.items(q=''), [])
        self.assertTrue(any(item['label'] == 'Shirt Remote Store' for item in self.items(q='sh', pincode='')))

    def test_guest_cannot_read_suggestions_and_post_is_not_supported(self):
        self.assertEqual(self.client.get(reverse('search_suggestions'), {'q': 'sh'}).status_code, 302)
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(reverse('search_suggestions'), {'q': 'sh'}).status_code, 405)
        response = self.client.get(reverse('search_suggestions'), {'q': 'sh'})
        self.assertIn('no-store', response['Cache-Control'])

    def test_inactive_shop_products_and_names_are_excluded(self):
        self.shop.user.is_active = False
        self.shop.user.save(update_fields=['is_active'])
        self.assertEqual(self.items(q='sh'), [])
