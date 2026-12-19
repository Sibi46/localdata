from urllib.parse import parse_qs, urlsplit
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from jobportal.test_support import TemporaryMediaMixin
from .models import AdminActivity, AdPost, CompanyProfile, Product, ProductImage, User
from .test_shop_catalog import image_file


@override_settings(SITE_URL='https://www.localfrom.com')
class PromotionToolsTests(TemporaryMediaMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('promote-superadmin', admin_role='super_admin')
        cls.owner = User.objects.create_user('promote-owner', user_type='shop', pincode='604408')
        cls.other = User.objects.create_user('promote-other', user_type='shop')
        cls.shop = CompanyProfile.objects.create(user=cls.owner, company_name='A & B Shop')
        cls.product = Product.objects.create(shop=cls.shop, name='Gold necklace', image='products/cover.jpg', price=100)
        cls.second = ProductImage.objects.create(product=cls.product, image='products/second.jpg', position=1)

    def test_whatsapp_links_include_correct_shop_and_product_and_rate_card(self):
        from .promotion_tools import promotion_whatsapp
        url = promotion_whatsapp(self.shop, self.product)
        self.assertEqual(urlsplit(url).netloc, 'wa.me')
        self.assertEqual(urlsplit(url).path, '/919361240355')
        text = parse_qs(urlsplit(url).query)['text'][0]
        self.assertIn('A & B Shop', text)
        self.assertIn('Gold necklace', text)
        self.assertIn('https://www.localfrom.com'+self.product.get_absolute_url(), text)
        self.client.force_login(self.owner)
        response = self.client.get(reverse('shop_promotion_plans'))
        self.assertContains(response, '399')
        self.assertContains(response, 'Shop + 3 products + 1 offer')
        self.assertNotContains(response, 'Featured placements rotate')
        self.assertNotContains(response, '7 days')
        self.assertContains(self.client.get(reverse('employer_dashboard')), 'Share shop &amp; QR')
        self.assertNotContains(self.client.get(reverse('employer_dashboard')), 'Promote your shop')
        self.assertContains(self.client.get(reverse('employer_dashboard')), 'Promote your product')

    def test_admin_all_products_search_and_permissions(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse('admin_all_products')).status_code, 403)
        self.assertEqual(self.client.post(reverse('admin_adjust_product_photo', args=[self.product.pk]), {}).status_code, 403)
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin_all_products'), {'q': 'necklace'})
        self.assertContains(response, self.product.name)
        self.assertEqual(response.context['page'].paginator.count, 1)
        self.assertEqual(self.client.get(reverse('admin_all_products'), {'q': 'not present'}).context['page'].paginator.count, 0)

    def test_admin_adjusts_second_photo_only_and_records_audit(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('admin_adjust_product_photo', args=[self.product.pk]), {
            'slot': str(self.second.pk), 'expected_file': 'products/second.jpg', 'image': image_file('adjusted.png')})
        self.assertEqual(response.status_code, 302)
        self.second.refresh_from_db(); self.product.refresh_from_db()
        self.assertNotEqual(self.second.image.name, 'products/second.jpg')
        self.assertEqual(self.product.image.name, 'products/cover.jpg')
        self.assertEqual(self.product.name, 'Gold necklace')
        self.assertEqual(self.product.price, 100)
        self.assertTrue(AdminActivity.objects.filter(action='adjust_photo', actor=self.admin).exists())

    def test_stale_photo_and_foreign_slot_do_not_save(self):
        self.client.force_login(self.admin)
        url = reverse('admin_adjust_product_photo', args=[self.product.pk])
        for slot, expected in [('cover', 'old/path.jpg'), ('999999', 'products/second.jpg')]:
            response = self.client.post(url, {'slot': slot, 'expected_file': expected, 'image': image_file()})
            self.assertEqual(response.status_code, 200)
        self.product.refresh_from_db(); self.assertEqual(self.product.image.name, 'products/cover.jpg')
        self.assertFalse(AdminActivity.objects.filter(action='adjust_photo').exists())

    def ad(self, placement, **extra):
        values = dict(user=self.owner, company_name=self.shop.company_name, title='Banner '+placement,
            description='Local ad', image='ads/input.jpg', creative_image='ads/design.jpg',
            status='approved', starts_at=timezone.localdate(), expires_at=timezone.localdate(), placement=placement)
        values.update(extra)
        return AdPost.objects.create(**values)

    def test_home_and_products_ads_are_separate_and_respect_dates(self):
        home = self.ad('home'); products = self.ad('products'); both = self.ad('both')
        self.ad('products', status='pending')
        self.ad('products', starts_at=timezone.localdate()+timezone.timedelta(days=1))
        self.client.force_login(self.owner)
        response = self.client.get('/')
        self.assertEqual({item.pk for item in response.context['homepage_ads']}, {home.pk, both.pk})
        response = self.client.get('/products/')
        self.assertEqual({item.pk for item in response.context['product_page_ads']}, {products.pk, both.pk})

    def test_admin_can_choose_products_placement_on_approval(self):
        ad = self.ad('home', status='pending', creative_image='')
        self.client.force_login(self.admin)
        response = self.client.post(reverse('pilot_admin_ad', args=[ad.pk]), {
            'decision': 'approve', 'placement': 'products', 'creative_image': image_file('banner.png')})
        self.assertEqual(response.status_code, 302)
        ad.refresh_from_db(); self.assertEqual(ad.placement, 'products'); self.assertEqual(ad.status, 'approved')
