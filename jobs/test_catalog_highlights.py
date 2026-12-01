from django.template.loader import render_to_string
from django.test import TestCase
from .catalog_highlights import home_selection, is_jewellery
from .models import CompanyProfile, Product, User


class HighlightTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        owner = User.objects.create_user('highlight-owner', pincode='604408', user_type='shop')
        cls.shop = CompanyProfile.objects.create(user=owner, company_name='Mixed shop', industry='Jewellery, Clothing')
        for category, count in [('Jewellery', 8), ('Women dress', 5), ('Electronics', 5)]:
            Product.objects.bulk_create([Product(shop=cls.shop, name=category+str(i), category=category,
                image='products/test.jpg') for i in range(count)])

    def test_home_mix_is_unique_and_prioritizes_jewellery_and_womenswear(self):
        chosen = home_selection(Product.objects.all())
        self.assertEqual(len(chosen), 8)
        self.assertEqual(len({item.pk for item in chosen}), 8)
        self.assertEqual(sum(item.category == 'Jewellery' for item in chosen), 4)
        self.assertEqual(sum(item.category == 'Women dress' for item in chosen), 2)
        self.assertEqual(sum(item.category == 'Electronics' for item in chosen), 2)

    def test_small_or_non_jewellery_catalog_still_fills_available_slots(self):
        products = Product.objects.filter(category='Electronics')
        self.assertEqual(len(home_selection(products)), 5)
        self.assertEqual(home_selection(products.none()), [])

    def test_filter_cannot_pull_products_outside_selected_area_or_visibility(self):
        products = Product.objects.filter(pk__lte=2, is_active=True, shop__user__pincode='604408')
        self.assertEqual({item.pk for item in home_selection(products)}, set(products.values_list('pk', flat=True)))

    def test_only_jewellery_gets_dark_class_on_both_card_types(self):
        jewel = Product.objects.filter(category='Jewellery').first()
        other = Product.objects.filter(category='Electronics').first()
        for template in ['shop/home_product_card.html', 'shop/product_card.html']:
            self.assertIn('jewellery-card', render_to_string(template, {'product': jewel}))
            self.assertNotIn('jewellery-card', render_to_string(template, {'product': other}))
        unknown = Product(shop=self.shop, name='Plain local item', category='')
        self.assertFalse(is_jewellery(unknown))
        unknown.name = 'Gold necklace'
        self.assertTrue(is_jewellery(unknown))
