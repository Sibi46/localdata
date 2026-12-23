import json,uuid
from datetime import datetime,timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo
from django.test import TestCase,override_settings
from django.utils import timezone
from django.core.cache import cache
from .models import User,CompanyProfile,Product,LocalOffer,PromotionPayment
from .shop_membership import is_visible,public_records,add_months
from .payment_workflow import record_capture
from .payments import PLANS

@override_settings(SHOP_MEMBERSHIP_ENFORCED=True,RAZORPAY_KEY_ID='rzp_test_fake',RAZORPAY_KEY_SECRET='synthetic')
class ShopMembershipTests(TestCase):
 def setUp(self):
  cache.clear()
  self.owner=User.objects.create_user('membership-owner',city='Vandavasi',pincode='604408')
  self.shop=CompanyProfile.objects.create(user=self.owner,company_name='New member shop')
  self.product=Product.objects.create(shop=self.shop,name='Member product',image='p.jpg')
  self.offer=LocalOffer.objects.create(owner=self.owner,business_name=self.shop.company_name,title='Member offer',discount_text='10% OFF')
  self.client.force_login(self.owner)
 def record(self,**kwargs):
  data=dict(user=self.owner,company=self.shop,plan='membership',amount=34900,receipt=uuid.uuid4().hex,order_id='order_'+uuid.uuid4().hex,status='created',is_test=False);data.update(kwargs);return PromotionPayment.objects.create(**data)
 def capture(self,r):
  return record_capture(r.order_id,{'id':'pay_'+str(r.pk),'order_id':r.order_id,'amount':r.amount,'currency':'INR','status':'captured'})
 def test_new_shop_hidden_while_owner_can_manage(self):
  self.assertFalse(is_visible(self.shop))
  self.assertFalse(public_records(Product.objects.all()).exists())
  self.assertFalse(public_records(LocalOffer.objects.all()).exists())
  self.assertEqual(self.client.get(self.shop.get_absolute_url()).status_code,404)
  self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code,404)
  self.assertRedirects(self.client.get('/employer/dashboard/'),'/payments/?plan=membership')
  self.assertEqual(self.shop.product_limit,20)
 def test_confirmed_payment_activates_calendar_months_once(self):
  now=datetime(2026,1,31,12,tzinfo=ZoneInfo('Asia/Kolkata'))
  r=self.record()
  with patch('django.utils.timezone.now',return_value=now):
   self.capture(r);r.refresh_from_db();self.assertEqual(timezone.localtime(r.ends_at).date().isoformat(),'2026-04-30')
   self.assertTrue(is_visible(self.shop));end=r.ends_at;self.capture(r);r.refresh_from_db();self.assertEqual(r.ends_at,end)
  self.assertEqual(Product.objects.count(),1)
 def test_early_renewal_stacks_expiry_and_lapsed_renews_from_now(self):
  first=self.capture(self.record());second=self.capture(self.record())
  self.assertEqual(second.starts_at,first.ends_at)
  self.assertEqual(second.ends_at,add_months(first.ends_at))
  PromotionPayment.objects.update(ends_at=timezone.now()-timedelta(days=1))
  before=timezone.now();third=self.capture(self.record());self.assertGreaterEqual(third.starts_at,before)
 def test_expiry_hides_without_deleting_and_renewal_restores(self):
  r=self.capture(self.record());self.assertTrue(public_records(Product.objects.all()).exists())
  r.ends_at=timezone.now()-timedelta(seconds=1);r.save()
  self.assertFalse(is_visible(self.shop));self.assertFalse(public_records(Product.objects.all()).exists())
  self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
  self.capture(self.record());self.assertTrue(is_visible(self.shop))
 def test_test_purchase_does_not_publish(self):
  r=self.capture(self.record(is_test=True));self.assertEqual(r.status,'active');self.assertFalse(is_visible(self.shop))
 def test_existing_exempt_shop_remains_free_and_cannot_buy_membership(self):
  self.shop.membership_required=False;self.shop.save();self.assertTrue(is_visible(self.shop))
  response=self.client.post('/api/create-order',json.dumps({'plan':'membership'}),content_type='application/json')
  self.assertEqual(response.status_code,400)
  self.assertContains(self.client.get('/payments/'),'No registration payment is required')
 def test_unpaid_shop_cannot_buy_promotion(self):
  response=self.client.post('/api/create-order',json.dumps({'plan':'shop'}),content_type='application/json');self.assertEqual(response.status_code,400)
 def test_new_prices_and_membership_order_amount(self):
  self.assertEqual({key:amount for key,(label,amount) in PLANS.items()},{'membership':34900,'shop':29900,'product':9900,'home_ad':49900,'product_ad':39900,'offer':7900,'combo':49900})
  with patch('jobs.payments.client') as factory:
   factory.return_value.order.create.return_value={'id':'order_membership','amount':34900,'currency':'INR'}
   response=self.client.post('/api/create-order',json.dumps({'plan':'membership'}),content_type='application/json');self.assertEqual(response.status_code,200)
   self.assertEqual(PromotionPayment.objects.get().amount,34900)
 def test_refund_removes_membership_and_public_search(self):
  from .payment_workflow import record_refund
  r=self.capture(self.record());self.assertTrue(is_visible(self.shop))
  record_refund(r,{'id':r.payment_id,'order_id':r.order_id,'amount_refunded':r.amount});self.assertFalse(is_visible(self.shop))
  response=self.client.get('/search/suggestions/',{'q':'Member'})
  self.assertNotContains(response,'Member product')

 def test_simulated_membership_allows_test_promotions_without_publishing(self):
  from .payment_workflow import TargetsForm
  self.capture(self.record(is_test=True))
  form=TargetsForm({'plan':'shop'},user=self.owner,plans=PLANS)
  self.assertTrue(form.is_valid(),form.errors)
  self.assertFalse(is_visible(self.shop))

 def test_back_without_payment_cannot_open_manage_or_publish(self):
  self.owner.user_type='individual';self.owner.save(update_fields=['user_type'])
  response=self.client.get('/account/')
  self.assertContains(response,'Shop registration payment pending')
  self.assertNotContains(response,'Manage my shop')
  self.assertNotContains(response,'Your shop is part of the neighbourhood')
  self.assertRedirects(self.client.get('/business/create/'),'/payments/?plan=membership')
  self.assertRedirects(self.client.get('/shop/share/'),'/payments/?plan=membership')
  response=self.client.post('/shop/products/easy/publish/','{}',content_type='application/json')
  self.assertEqual(response.status_code,403)
  self.assertEqual(response.json()['redirect'],'/payments/?plan=membership')
  self.owner.refresh_from_db();self.assertEqual(self.owner.user_type,'individual')
 def test_new_registration_stays_draft_and_does_not_promote_user_role(self):
  person=User.objects.create_user('draft-person',user_type='individual')
  self.client.force_login(person)
  data={'name':'Unpaid new shop','pincode':'604408','city':'Vandavasi'}
  self.assertRedirects(self.client.post('/business/create/',data),'/payments/?plan=membership')
  person.refresh_from_db();self.assertEqual(person.user_type,'individual')
  draft=CompanyProfile.objects.get(user=person)
  self.assertTrue(draft.membership_required)
  self.assertFalse(is_visible(draft))
  self.client.post('/business/create/',data)
  self.assertEqual(CompanyProfile.objects.filter(user=person).count(),1)
 def test_expired_or_refunded_shop_keeps_owner_management(self):
  record=self.capture(self.record())
  record.ends_at=timezone.now()-timedelta(days=1);record.save()
  self.assertEqual(self.client.get('/employer/dashboard/').status_code,200)
  self.assertFalse(is_visible(self.shop))
 def test_existing_free_shop_manage_not_blocked(self):
  self.shop.membership_required=False;self.shop.save()
  self.assertEqual(self.client.get('/employer/dashboard/').status_code,200)
 def test_unpaid_shop_not_listed_for_other_users(self):
  viewer=User.objects.create_user('shop-viewer')
  self.client.force_login(viewer)
  for path in ['/','/businesses/','/businesses/?sort=popular','/products/','/food/']:
   self.assertNotContains(self.client.get(path),self.shop.company_name)
  data=self.client.get('/home/feed/').json()
  self.assertNotIn(self.shop.pk,data['shop_ids'])
  self.assertNotIn(self.product.pk,data['product_ids'])
  self.assertEqual(self.client.get(self.shop.get_absolute_url()).status_code,404)
  self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code,404)
