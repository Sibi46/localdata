from decimal import Decimal
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from uuid import uuid4
from unittest.mock import patch
from .models import EstateListing, EstatePhoto, User, UserNotification


def picture(name='image.png'):
    data=BytesIO();Image.new('RGB',(40,40),'green').save(data,format='PNG')
    return SimpleUploadedFile(name,data.getvalue(),content_type='image/png')


class EstatesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner=User.objects.create_user('estate-owner',phone='9876501111')
        cls.buyer=User.objects.create_user('estate-buyer',phone='9876502222')
        cls.admin=User.objects.create_user('estate-admin',admin_role='super_admin')
        cls.staff=User.objects.create_user('estate-staff',is_staff=True)

    def setUp(self):
        self.directory=TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.settings_override=override_settings(ESTATES_PRIVATE_ROOT=Path(self.directory.name))
        self.settings_override.enable();self.addCleanup(self.settings_override.disable)
        self.client.force_login(self.owner)

    def data(self,**values):
        result={'submission_id':str(uuid4()),'title':'Owner land','seller_name':'Estate Owner','contact_phone':'9876501111',
            'property_type':'land','deal':'sale','city':'Vandavasi','address':'12 Market Road',
            'landmark':'Near school','area':'1200','area_unit':'sqft','price':'500000',
            'description':'Owner-direct property with road access.','latitude':'12.5','longitude':'79.6',
            'id_type':'driving','selfie':picture('selfie.png'),'id_document':picture('id.png'),
            'property_photos':[picture(f'photo{i}.png') for i in range(5)],
            'owner_declaration':'on','privacy_consent':'on'}
        result.update(values);return result

    def create(self,**values):
        response=self.client.post(reverse('estate_add'),self.data(**values))
        self.assertEqual(response.status_code,302,getattr(response,'context',None) and response.context['form'].errors)
        return EstateListing.objects.latest('pk')

    def review(self,listing,decision='approve',called=True,**extra):
        listing.refresh_from_db();self.client.force_login(self.admin)
        data={'revision':listing.revision,'decision':decision,'note':'Seller called and details reviewed.'}
        if called:data['call_confirmed']='on'
        data.update(extra)
        return self.client.post(reverse('estate_admin_review',args=[listing.pk]),data)

    def test_required_uploads_declarations_and_exact_location(self):
        for changes in [{'property_photos':[picture()]},{'owner_declaration':''},
            {'privacy_consent':''},{'latitude':'91'},{'selfie':None},
            {'id_document':SimpleUploadedFile('fake.png',b'not an image',content_type='image/png')}]:
            data=self.data();data.update(changes)
            data={key:value for key,value in data.items() if value is not None}
            response=self.client.post(reverse('estate_add'),data)
            self.assertEqual(response.status_code,200)
            self.assertFalse(EstateListing.objects.exists())
        listing=self.create(status='approved',owner=self.buyer.pk)
        self.assertEqual(listing.owner,self.owner)
        self.assertEqual(listing.status,'pending')
        self.assertEqual(listing.photos.count(),5)
        self.assertEqual(listing.selfie.storage.location,str(Path(self.directory.name).resolve()))
        with listing.selfie.open('rb') as stream:
            self.assertEqual(Image.open(stream).format,'JPEG')

    def test_first_three_and_extra_permission_do_not_publish_automatically(self):
        first=[self.create(title=f'Property {i}') for i in range(3)]
        self.assertTrue(all(item.status=='pending' and not item.uses_extra_slot for item in first))
        fourth=self.create(title='Fourth property')
        self.assertEqual(fourth.status,'extra');self.assertTrue(fourth.uses_extra_slot)
        self.assertEqual(self.review(fourth).status_code,200)
        self.assertEqual(self.review(fourth,'allow_extra',called=False).status_code,302)
        fourth.refresh_from_db();self.assertEqual(fourth.status,'pending')
        self.assertTrue(fourth.extra_authorized)
        self.assertEqual(self.review(fourth).status_code,302)
        fourth.refresh_from_db();self.assertEqual(fourth.status,'approved')

    def test_pending_and_identity_media_are_private(self):
        listing=self.create()
        self.client.force_login(self.buyer)
        self.assertNotContains(self.client.get(reverse('estate_browse')),'Owner land')
        self.assertEqual(self.client.get(listing.get_absolute_url()).status_code,404)
        for kind in ['selfie','identity','photo1']:
            self.assertEqual(self.client.get(reverse('estate_media',args=[listing.pk,kind])).status_code,404)
        self.assertEqual(self.review(listing,called=False).status_code,200)
        self.assertEqual(self.review(listing).status_code,302)
        self.client.force_login(self.buyer)
        page=self.client.get(listing.get_absolute_url())
        self.assertContains(page,'Call owner');self.assertNotContains(page,'12 Market Road')
        self.assertNotContains(page,'Get Directions')
        for kind in ['selfie','identity']:
            self.assertEqual(self.client.get(reverse('estate_media',args=[listing.pk,kind])).status_code,404)
        response=self.client.get(reverse('estate_photo',args=[listing.pk,1]))
        self.assertEqual(response.status_code,200);response.close()
        self.client.force_login(self.admin)
        response=self.client.get(reverse('estate_media',args=[listing.pk,'identity']))
        self.assertEqual(response.status_code,200);self.assertIn('no-store',response['Cache-Control']);response.close()

    def test_approved_edits_require_review_and_stale_admin_cannot_approve(self):
        listing=self.create(show_exact_location='on')
        old_revision=listing.revision
        self.assertEqual(self.review(listing).status_code,302)
        self.client.force_login(self.owner);listing.refresh_from_db()
        response=self.client.post(reverse('estate_edit',args=[listing.pk]),self.data(
            title='Updated land',revision=listing.revision,show_exact_location='on'))
        self.assertEqual(response.status_code,302)
        listing.refresh_from_db();self.assertEqual(listing.status,'pending')
        self.assertEqual(listing.photos.count(),5)
        self.client.force_login(self.admin)
        response=self.client.post(reverse('estate_admin_review',args=[listing.pk]),{
            'revision':old_revision,'decision':'approve','call_confirmed':'on'})
        self.assertEqual(response.status_code,200)
        listing.refresh_from_db();self.assertEqual(listing.status,'pending')
        self.assertTrue(listing.directions_url)

    def test_hide_delete_permissions_and_private_file_cleanup(self):
        listing=self.create();names=[listing.selfie.name,listing.id_document.name]+list(listing.photos.values_list('image',flat=True))
        url=reverse('estate_status',args=[listing.pk])
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(url,{'action':'delete'}).status_code,404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url,{'action':'hidden'}).status_code,302)
        listing.refresh_from_db();self.assertEqual(listing.status,'hidden')
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(url,{'action':'delete'}).status_code,302)
        self.assertFalse(EstateListing.objects.exists())
        self.assertTrue(all(not (Path(self.directory.name)/name).exists() for name in names))

    def test_superadmin_only_and_csrf(self):
        listing=self.create()
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('estate_admin')).status_code,403)
        self.assertEqual(self.client.get(reverse('estate_admin_review',args=[listing.pk])).status_code,403)
        secure=Client(enforce_csrf_checks=True);secure.force_login(self.owner)
        self.assertEqual(secure.post(reverse('estate_add'),self.data()).status_code,403)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse('estate_edit',args=[listing.pk])).status_code,404)

    def test_edit_can_retain_private_uploads_and_change_location_consent(self):
        listing=self.create(show_exact_location='on')
        old_selfie=listing.selfie.name
        data=self.data(revision=listing.revision)
        for key in ['selfie','id_document','property_photos']:data.pop(key)
        self.assertEqual(self.client.post(reverse('estate_edit',args=[listing.pk]),data).status_code,302)
        listing.refresh_from_db()
        self.assertEqual(listing.selfie.name,old_selfie)
        self.assertEqual(listing.photos.count(),5)
        self.assertFalse(listing.show_exact_location)

    def test_repeated_submission_does_not_create_another_listing(self):
        token=str(uuid4())
        self.create(submission_id=token)
        self.assertEqual(self.client.post(reverse('estate_add'),self.data(submission_id=token)).status_code,302)
        self.assertEqual(EstateListing.objects.count(),1)

    def test_hidden_property_releases_free_slot_and_only_one_extra_request_waits(self):
        records=[self.create(title=f'Free {i}') for i in range(3)]
        self.create(title='Extra request')
        response=self.client.post(reverse('estate_add'),self.data(title='Duplicate extra request'))
        self.assertEqual(response.status_code,200)
        self.assertEqual(EstateListing.objects.count(),4)
        self.client.post(reverse('estate_status',args=[records[0].pk]),{'action':'hidden'})
        replacement=self.create(title='Replacement free property')
        self.assertEqual(replacement.status,'pending')
        self.assertFalse(replacement.uses_extra_slot)

    def test_failed_submission_rolls_back_database_and_removes_new_private_uploads(self):
        with patch('jobs.estates.EstatePhoto.save',side_effect=RuntimeError('Injected photo failure')):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse('estate_add'),self.data())
        self.assertFalse(EstateListing.objects.exists())
        self.assertFalse(list(Path(self.directory.name).rglob('*.jpg')))
