from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from .models import AdminActivity, CompanyProfile, Product, ShopCallVisit, User


class ShopControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('order-superadmin', admin_role='super_admin')
        cls.viewer = User.objects.create_user('call-viewer', pincode='604408')
        cls.other_viewer = User.objects.create_user('call-viewer-two', pincode='604408')
        cls.owner = User.objects.create_user('call-shop-owner', user_type='shop', pincode='604408', phone='9876543210')
        cls.owner_two = User.objects.create_user('order-owner-two', user_type='shop', pincode='604408')
        cls.owner_three = User.objects.create_user('order-owner-three', user_type='shop', pincode='604408')
        cls.first = CompanyProfile.objects.create(user=cls.owner, company_name='Z Shop', display_priority=1)
        cls.second = CompanyProfile.objects.create(user=cls.owner_two, company_name='Y Shop', display_priority=2)
        cls.normal = CompanyProfile.objects.create(user=cls.owner_three, company_name='A Shop')
        cls.product = Product.objects.create(shop=cls.first, name='Call product', image='products/example.jpg')

    def setUp(self):
        for viewer in [self.viewer, self.other_viewer]:
            cache.delete(f'shop-call-tap:{self.first.pk}:{viewer.pk}')

    def test_default_home_and_shop_order_use_admin_priority_but_explicit_sort_is_retained(self):
        self.client.force_login(self.viewer)
        page = self.client.get('/businesses/').context['businesses']
        self.assertEqual([item.pk for item in page], [self.first.pk, self.second.pk, self.normal.pk])
        shops = self.client.get('/').context['business_logos']
        self.assertEqual([item.pk for item in shops][:2], [self.first.pk, self.second.pk])
        sorted_shops = self.client.get('/businesses/?sort=rating').context['businesses']
        self.assertEqual(sorted_shops[0].pk, self.normal.pk)

    def test_admin_can_save_and_reset_order_with_audit(self):
        self.client.force_login(self.admin)
        url = reverse('admin_shop_order', args=[self.normal.pk])
        self.assertEqual(self.client.post(url, {'display_priority': 1}).status_code, 302)
        self.normal.refresh_from_db(); self.assertEqual(self.normal.display_priority, 1)
        self.client.post(url, {'display_priority': 0})
        self.normal.refresh_from_db(); self.assertEqual(self.normal.display_priority, 0)
        self.assertEqual(AdminActivity.objects.filter(action='set_order').count(), 2)
        self.assertEqual(self.client.post(url, {'display_priority': -1}).status_code, 400)

    def test_order_permissions_and_csrf(self):
        url = reverse('admin_shop_order', args=[self.first.pk])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {'display_priority': 4}).status_code, 403)
        csrf = Client(enforce_csrf_checks=True); csrf.force_login(self.admin)
        self.assertEqual(csrf.post(url, {'display_priority': 4}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_counts_unique_members_repeats_and_rapid_tap_deduplication(self):
        url = reverse('shop_call_click', args=[self.first.pk])
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.post(url).status_code, 204)
        self.client.post(url)
        self.assertEqual(ShopCallVisit.objects.get().click_count, 1)
        cache.delete(f'shop-call-tap:{self.first.pk}:{self.viewer.pk}')
        self.client.post(url, {'viewer': self.other_viewer.pk})
        self.assertEqual(ShopCallVisit.objects.get(viewer=self.viewer).click_count, 2)
        self.client.force_login(self.other_viewer); self.client.post(url)
        self.client.force_login(self.admin)
        report = self.client.get(reverse('admin_shop_calls'))
        shop = report.context['page'][0]
        self.assertEqual((shop.call_members, shop.call_clicks), (2, 3))
        detail = self.client.get(reverse('pilot_admin_shop', args=[self.first.pk]))
        self.assertEqual(detail.context['call_stats']['members'], 2)
        self.assertEqual(detail.context['call_stats']['clicks'], 3)

    def test_owner_admin_tracking_optouts_and_csrf_do_not_count(self):
        url = reverse('shop_call_click', args=[self.first.pk])
        for user in [self.owner, self.admin]:
            self.client.force_login(user); self.client.post(url)
        self.client.force_login(self.viewer)
        self.client.post(url, HTTP_DNT='1'); self.client.post(url, HTTP_SEC_GPC='1')
        csrf = Client(enforce_csrf_checks=True); csrf.force_login(self.viewer)
        self.assertEqual(csrf.post(url).status_code, 403)
        self.assertFalse(ShopCallVisit.objects.exists())
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_public_phone_links_keep_tel_destination_and_add_tracking(self):
        self.client.force_login(self.viewer)
        for path in [self.first.get_absolute_url(), self.product.get_absolute_url()]:
            response = self.client.get(path)
            self.assertContains(response, 'href="tel:9876543210"')
            self.assertContains(response, f'data-shop-call-url="{reverse("shop_call_click", args=[self.first.pk])}"')
        self.assertEqual(self.client.get(reverse('admin_shop_calls')).status_code, 403)
