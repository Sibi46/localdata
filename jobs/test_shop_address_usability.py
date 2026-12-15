from django.test import TestCase
from django.urls import reverse

from .models import CompanyProfile, ShopProfile, User, UserNotification


class ShopAddressUsabilityTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('address-owner', phone='9876501789', first_name='Owner')
        self.client.force_login(self.owner)

    def create_shop(self, address=''):
        return self.client.post(reverse('business_create'), {
            'account_type': 'shop', 'name': 'Address shop', 'category': 'Food, Bakery',
            'pincode': '604408', 'city': 'Vandavasi', 'address': address,
        })

    def test_shop_creation_accepts_logo_and_banner_together(self):
        import io
        import tempfile
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings

        def photo(name, size):
            output = io.BytesIO()
            Image.new('RGB', size, '#345678').save(output, format='JPEG')
            return SimpleUploadedFile(name, output.getvalue(), content_type='image/jpeg')

        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            response = self.client.post(reverse('business_create'), {
                'name': 'Photo shop', 'category': 'Clothing',
                'pincode': '604408', 'city': 'Vandavasi',
                'logo': photo('logo.jpg', (512, 512)),
                'banner_image': photo('banner.jpg', (1600, 400)),
            })
            self.assertRedirects(response, reverse('employer_dashboard'), fetch_redirect_response=False)
            company = CompanyProfile.objects.get(user=self.owner)
            shop = ShopProfile.objects.get(user=self.owner)
            self.assertTrue(company.logo.storage.exists(company.logo.name))
            self.assertTrue(company.banner_image.storage.exists(company.banner_image.name))
            self.assertEqual(shop.logo.name, company.logo.name)
            self.assertEqual(shop.banner_image.name, company.banner_image.name)
            # Retrying an already completed shop setup must not create a second shop.
            self.client.post(reverse('business_create'), {'name': 'Duplicate'})
            self.assertEqual(CompanyProfile.objects.filter(user=self.owner).count(), 1)

    def test_address_is_optional_during_creation(self):
        self.assertEqual(self.create_shop().status_code, 302)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.address, '')
        self.assertTrue(CompanyProfile.objects.filter(user=self.owner).exists())

    def test_address_saved_when_entered_during_creation(self):
        self.assertEqual(self.create_shop('12 Market Street').status_code, 302)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.address, '12 Market Street')

    def test_owner_can_edit_and_clear_shop_address_after_creation(self):
        self.create_shop('12 Market Street')
        shop = CompanyProfile.objects.get(user=self.owner)
        response = self.client.get(reverse('employer_dashboard'))
        self.assertContains(response, 'class="owner-edit-shop"')
        self.assertContains(response, 'Edit shop')
        self.assertEqual(response.content.count(b'name="address"'), 1)
        for address in ('25 New Street', ''):
            response = self.client.post(reverse('employer_dashboard'), {
                'dashboard_profile': '1', 'first_name': 'Owner', 'last_name': '',
                'email': '', 'whatsapp': '', 'city': 'Vandavasi', 'address': address,
                'company_name': shop.company_name, 'industry': shop.industry,
                'description': '', 'website': '', 'company_size': '',
                'pincode': '604408', 'preferred_pincode_1': '', 'preferred_pincode_2': '',
                'business_phone': '',
            })
            self.assertEqual(response.status_code, 302)
            self.owner.refresh_from_db()
            self.assertEqual(self.owner.address, address)

    def test_existing_legacy_shop_is_reused_without_duplicate_error(self):
        legacy = ShopProfile.objects.create(user=self.owner, shop_name='Old shop',
            logo='business_logos/existing.jpg', banner_image='business_banners/existing.jpg',
            website='https://example.com')
        self.assertEqual(self.create_shop().status_code, 302)
        legacy.refresh_from_db()
        company = CompanyProfile.objects.get(user=self.owner)
        self.assertEqual(ShopProfile.objects.filter(user=self.owner).count(), 1)
        self.assertEqual(legacy.shop_name, company.company_name)
        self.assertEqual(legacy.logo.name, company.logo.name)
        self.assertEqual(company.logo.name, 'business_logos/existing.jpg')
        self.assertEqual(company.banner_image.name, 'business_banners/existing.jpg')
        self.assertEqual(legacy.website, 'https://example.com')
        # A repeated submit redirects without creating or overwriting another shop.
        self.assertEqual(self.create_shop().status_code, 302)
        self.assertEqual(CompanyProfile.objects.filter(user=self.owner).count(), 1)
        self.assertEqual(ShopProfile.objects.filter(user=self.owner).count(), 1)

    def test_shop_creation_links_disappear_after_registration(self):
        for path in ['/', '/businesses/', reverse('personal_account')]:
            self.assertContains(self.client.get(path), reverse('business_create'))
        self.assertEqual(self.create_shop().status_code, 302)
        for path in ['/', '/businesses/', reverse('personal_account')]:
            page = self.client.get(path)
            self.assertNotContains(page, reverse('business_create'))
            self.assertNotContains(page, '/register/?type=shop')
            self.assertNotContains(page, '/register/?type=company')
            self.assertContains(page, reverse('employer_dashboard'))
        self.assertRedirects(self.client.get(reverse('business_create')),
                             reverse('employer_dashboard'), fetch_redirect_response=False)
        self.assertRedirects(self.create_shop(), reverse('employer_dashboard'),
                             fetch_redirect_response=False)
        self.assertEqual(CompanyProfile.objects.filter(user=self.owner).count(), 1)
        self.assertEqual(ShopProfile.objects.filter(user=self.owner).count(), 1)

    def test_single_shop_flow_has_no_account_type_selector(self):
        page = self.client.get(reverse('business_create') + '?type=company')
        self.assertNotContains(page, 'name="account_type"')
        self.assertContains(page, 'Create your shop')
        response = self.client.post(reverse('business_create'), {
            'name': 'Single flow shop', 'category': 'Food',
            'pincode': '604408', 'city': 'Vandavasi',
        })
        self.assertEqual(response.status_code, 302)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.user_type, 'shop')
        self.assertEqual(ShopProfile.objects.get(user=self.owner).shop_name, 'Single flow shop')
        self.assertTrue(CompanyProfile.objects.filter(user=self.owner).exists())

    def test_old_company_form_submission_uses_same_shop_flow(self):
        response = self.client.post(reverse('business_create'), {
            'account_type': 'company', 'name': 'Old form shop',
            'pincode': '604408', 'city': 'Vandavasi',
        })
        self.assertEqual(response.status_code, 302)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.user_type, 'shop')
        self.assertEqual(ShopProfile.objects.filter(user=self.owner).count(), 1)

    def test_channel_link_is_available_and_shop_thanks_is_sent_once(self):
        channel = 'https://whatsapp.com/channel/0029VbE0Yg8LCoX8iEy7vF1y'
        self.assertContains(self.client.get(reverse('personal_account')), channel)
        self.assertEqual(self.create_shop().status_code, 302)
        notes = UserNotification.objects.filter(user=self.owner, title='Thank you for joining LocalFrom!')
        self.assertEqual(notes.count(), 1)
        self.assertEqual(notes.get().link, '/employer/dashboard/')
        self.assertContains(self.client.get(reverse('employer_dashboard')), channel)
        self.assertEqual(self.create_shop().status_code, 302)
        self.assertEqual(notes.count(), 1)
