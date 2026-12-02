from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from .models import AdminActivity, AdPost, CompanyProfile, User, UserNotification


class AdRemovalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user('remove-ad-admin', admin_role='super_admin')
        cls.owner = User.objects.create_user('remove-ad-owner', user_type='shop')
        cls.shop = CompanyProfile.objects.create(user=cls.owner, company_name='Ad Shop')
        cls.ad = AdPost.objects.create(user=cls.owner, company_name='Ad Shop', title='Live banner',
            description='Promotion', image='ads/input.jpg', creative_image='ads/banner.jpg',
            status='approved', placement='both', views=13, clicks=4)

    def test_confirmation_get_and_invalid_post_do_not_remove(self):
        self.client.force_login(self.admin)
        url = reverse('admin_remove_ad', args=[self.ad.pk])
        self.assertContains(self.client.get(url), 'Type REMOVE to confirm')
        for data in [{}, {'reason': 'Test', 'confirmation': 'wrong'}, {'confirmation': 'REMOVE'}]:
            self.assertEqual(self.client.post(url, data).status_code, 200)
        self.ad.refresh_from_db(); self.assertEqual(self.ad.status, 'approved')
        self.assertFalse(UserNotification.objects.exists())

    def test_removal_hides_both_placements_and_preserves_history_once(self):
        self.client.force_login(self.admin)
        url = reverse('admin_remove_ad', args=[self.ad.pk])
        data = {'reason': 'Campaign cancelled', 'confirmation': 'REMOVE'}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.client.post(url, data)
        self.ad.refresh_from_db()
        self.assertEqual(self.ad.status, 'removed')
        self.assertEqual((self.ad.views, self.ad.clicks), (13, 4))
        self.assertFalse(self.ad.is_live)
        self.assertEqual(AdminActivity.objects.filter(action='remove', section='ads').count(), 1)
        self.assertEqual(UserNotification.objects.filter(user=self.owner, title='Your ad was removed').count(), 1)
        self.assertNotContains(self.client.get('/'), 'Live banner')
        self.assertEqual(self.client.get('/products/').context['product_page_ads'], [])
        self.assertEqual(self.client.get(reverse('sponsored_post_detail', args=[self.ad.pk])).status_code, 404)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse('ad_applications')), 'Campaign cancelled')

    def test_member_access_and_csrf_are_enforced(self):
        url = reverse('admin_remove_ad', args=[self.ad.pk])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {'reason': 'Test', 'confirmation': 'REMOVE'}).status_code, 403)
        csrf = Client(enforce_csrf_checks=True); csrf.force_login(self.admin)
        self.assertEqual(csrf.post(url, {'reason': 'Test', 'confirmation': 'REMOVE'}).status_code, 403)
        self.ad.refresh_from_db(); self.assertEqual(self.ad.status, 'approved')

    def test_admin_removed_filter_and_detail_status(self):
        self.ad.status = 'removed'; self.ad.reject_note = 'Expired artwork'; self.ad.save()
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('pilot_admin_ads'), {'status': 'removed'}), 'Live banner')
        self.assertContains(self.client.get(reverse('pilot_admin_ad', args=[self.ad.pk])), 'Expired artwork')

    def test_republish_same_ad_keeps_design_and_counts_and_is_idempotent(self):
        self.ad.status = 'removed'; self.ad.save(update_fields=['status'])
        self.client.force_login(self.admin)
        url = reverse('admin_republish_ad', args=[self.ad.pk])
        self.assertContains(self.client.get(url), 'Republish ad')
        self.ad.refresh_from_db(); self.assertEqual(self.ad.status, 'removed')
        today = timezone.localdate()
        data = {'placement': 'both', 'starts_at': str(today), 'ends_at': str(today+timezone.timedelta(days=6))}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.client.post(url, data)
        self.ad.refresh_from_db()
        self.assertEqual(AdPost.objects.count(), 1)
        self.assertEqual(self.ad.creative_image.name, 'ads/banner.jpg')
        self.assertEqual((self.ad.views, self.ad.clicks), (13, 4))
        self.assertTrue(self.ad.is_live)
        self.assertEqual(self.ad.placement, 'both')
        self.assertEqual(UserNotification.objects.filter(title='Your ad is published again').count(), 1)
        self.assertEqual(AdminActivity.objects.filter(action='republish').count(), 1)

    def test_republish_rejects_bad_dates_and_inactive_owner(self):
        self.ad.status = 'removed'; self.ad.save(update_fields=['status'])
        self.client.force_login(self.admin)
        url = reverse('admin_republish_ad', args=[self.ad.pk])
        today = timezone.localdate()
        self.assertEqual(self.client.post(url, {'placement': 'both', 'starts_at': str(today),
            'ends_at': str(today-timezone.timedelta(days=1))}).status_code, 200)
        self.owner.is_active = False; self.owner.save(update_fields=['is_active'])
        self.assertEqual(self.client.post(url, {'placement': 'home', 'starts_at': str(today), 'ends_at': str(today)}).status_code, 200)
        self.ad.refresh_from_db(); self.assertEqual(self.ad.status, 'removed')

    def test_republish_permissions_and_csrf(self):
        self.ad.status = 'removed'; self.ad.save(update_fields=['status'])
        url = reverse('admin_republish_ad', args=[self.ad.pk])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url, {}).status_code, 403)
        csrf = Client(enforce_csrf_checks=True); csrf.force_login(self.admin)
        self.assertEqual(csrf.post(url, {}).status_code, 403)
