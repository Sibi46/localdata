import json,uuid,hmac,hashlib
from datetime import timedelta
from unittest.mock import patch
import razorpay
from django.test import TestCase,Client,override_settings
from django.utils import timezone
from django.core.cache import cache
from .models import User,CompanyProfile,Product,AdPost,PromotionPayment,PaymentWebhookEvent
from .payment_workflow import record_capture,approve,sponsored

@override_settings(RAZORPAY_KEY_ID='rzp_test_fake',RAZORPAY_KEY_SECRET='synthetic',RAZORPAY_WEBHOOK_SECRET='webhook-test')
class PaymentTests(TestCase):
 def setUp(self):
  cache.clear()
  self.owner=User.objects.create_user('pay-owner',city='Vandavasi')
  self.shop=CompanyProfile.objects.create(user=self.owner,company_name='Pay shop')
  self.other=User.objects.create_user('other-owner')
  self.admin=User.objects.create_user('pay-admin',admin_role='super_admin')
  self.product=Product.objects.create(shop=self.shop,name='Product',image='product.jpg')
  self.client.force_login(self.owner)
  self.mock=patch('jobs.payments.client').start();self.addCleanup(patch.stopall);self.api=self.mock.return_value
  self.api.order.create.return_value={'id':'order_fake','amount':29900,'currency':'INR'}
 def post(self,url,data):return self.client.post(url,json.dumps(data),content_type='application/json')
 def record(self,**kwargs):
  data=dict(user=self.owner,company=self.shop,plan='shop',amount=29900,receipt=uuid.uuid4().hex,order_id='order_'+uuid.uuid4().hex,status='created',is_test=True);data.update(kwargs);return PromotionPayment.objects.create(**data)
 def payment(self,r):return {'id':'pay_'+str(r.pk),'order_id':r.order_id,'amount':r.amount,'currency':'INR','status':'captured'}
 def test_create_and_history_private(self):
  self.assertEqual(self.post('/api/create-order',{'plan':'shop'}).status_code,200)
  r=PromotionPayment.objects.get();self.assertEqual(r.status,'created');self.assertTrue(r.is_test)
  self.assertContains(self.client.get('/payments/'),'order_fake')
  self.client.force_login(self.other);self.assertNotContains(self.client.get('/payments/'),'order_fake')
 def test_invalid_price_and_targets(self):
  foreign_shop=CompanyProfile.objects.create(user=self.other,company_name='Foreign')
  foreign=Product.objects.create(shop=foreign_shop,name='Foreign',image='foreign.jpg')
  for data in [{'plan':'shop','amount':99},{'plan':'invalid'},{'plan':'product','products':[foreign.pk]},{'plan':'combo','products':[self.product.pk]},{'plan':'home_ad'}]:
   self.assertEqual(self.post('/api/create-order',data).status_code,400)
  self.api.order.create.assert_not_called()
 def test_auth_csrf(self):
  self.assertEqual(Client().post('/api/create-order','{}',content_type='application/json').status_code,401)
  strict=Client(enforce_csrf_checks=True);strict.force_login(self.owner)
  self.assertEqual(strict.post('/api/create-order','{}',content_type='application/json').status_code,403)
 def test_auth_rejected(self):
  self.api.order.create.side_effect=razorpay.errors.BadRequestError('Authentication failed')
  self.assertEqual(self.post('/api/create-order',{'plan':'shop'}).status_code,401)
  self.assertEqual(PromotionPayment.objects.get().status,'failed')
 def test_verify_idempotent_and_owner_bound(self):
  r=self.record();self.api.order.fetch.return_value={'id':r.order_id,'notes':{'user_id':str(self.owner.pk)},'amount':r.amount,'currency':'INR'};self.api.payment.fetch.return_value=self.payment(r)
  data={'razorpay_order_id':r.order_id,'razorpay_payment_id':'pay_'+str(r.pk),'razorpay_signature':'fake'}
  for _ in range(2):self.assertEqual(self.post('/api/verify-payment',data).status_code,200)
  r.refresh_from_db();self.assertEqual(r.status,'paid');self.assertIsNone(r.starts_at)
  self.assertContains(self.client.get('/payments/'),'data-payment-confirmed')
  self.assertNotContains(self.client.get('/payments/'),'data-payment-confirmed')
  self.client.force_login(self.other);self.assertEqual(self.post('/api/verify-payment',data).status_code,400)
 def test_bad_signature_and_amount(self):
  r=self.record();self.api.order.fetch.return_value={'id':r.order_id,'notes':{'user_id':str(self.owner.pk)}}
  self.api.utility.verify_payment_signature.side_effect=razorpay.errors.SignatureVerificationError('bad')
  self.assertEqual(self.post('/api/verify-payment',{'razorpay_order_id':r.order_id,'razorpay_payment_id':'pay_bad','razorpay_signature':'bad'}).status_code,400)
  data=self.payment(r);data['amount']=100
  with self.assertRaises(ValueError):record_capture(r.order_id,data)
  r.refresh_from_db();self.assertEqual(r.status,'created')
 def test_approval_exact_period_idempotent_test_isolation(self):
  r=self.record(status='paid');self.client.force_login(self.admin);url=f'/super-admin/payments/{r.pk}/review/'
  self.client.post(url,{'action':'approve'});r.refresh_from_db();self.assertEqual(r.status,'active');self.assertEqual(r.ends_at-r.starts_at,timedelta(days=30));end=r.ends_at
  self.client.post(url,{'action':'approve'});r.refresh_from_db();self.assertEqual(r.ends_at,end)
  self.assertFalse(sponsored(CompanyProfile.objects.all()).get(pk=self.shop.pk).is_sponsored)
 def test_live_rank_and_expiry(self):
  r=self.record(status='paid',is_test=False);approve(r,self.admin)
  self.assertTrue(sponsored(CompanyProfile.objects.all()).get(pk=self.shop.pk).is_sponsored)
  r.ends_at=timezone.now()-timedelta(seconds=1);r.save();self.assertFalse(sponsored(CompanyProfile.objects.all()).get(pk=self.shop.pk).is_sponsored)
 def test_nonadmin_and_unpaid(self):
  r=self.record();self.assertEqual(self.client.post(f'/super-admin/payments/{r.pk}/review/',{'action':'approve'}).status_code,403)
  with self.assertRaises(ValueError):approve(r,self.admin)
 def test_webhook_exact_body_duplicate_and_bad_signature(self):
  r=self.record();raw=json.dumps({'event':'payment.captured','payload':{'payment':{'entity':self.payment(r)}}})
  signature=hmac.new(b'webhook-test',raw.encode(),hashlib.sha256).hexdigest();self.client.logout()
  for _ in range(2):self.assertEqual(self.client.post('/api/razorpay/webhook/',raw,content_type='application/json',HTTP_X_RAZORPAY_SIGNATURE=signature,HTTP_X_RAZORPAY_EVENT_ID='evt_1').status_code,200)
  r.refresh_from_db();self.assertEqual(r.status,'paid');self.assertEqual(PaymentWebhookEvent.objects.count(),1)
  self.assertEqual(self.client.post('/api/razorpay/webhook/',raw,content_type='application/json',HTTP_X_RAZORPAY_SIGNATURE='bad',HTTP_X_RAZORPAY_EVENT_ID='evt_bad').status_code,400)
 def test_refund_retry_guard_and_reconcile(self):
  r=self.record(status='rejected',payment_id='pay_refund');self.client.force_login(self.admin)
  self.api.payment.fetch.return_value={'id':r.payment_id,'order_id':r.order_id,'amount_refunded':0}
  for _ in range(2):self.client.post(f'/super-admin/payments/{r.pk}/refund/')
  self.api.payment.refund.assert_called_once()
  self.api.payment.fetch.return_value['amount_refunded']=r.amount;self.client.post(f'/super-admin/payments/{r.pk}/reconcile/');r.refresh_from_db();self.assertEqual(r.status,'refunded')
 def test_banner_requires_final_design_test_does_not_publish(self):
  ad=AdPost.objects.create(user=self.owner,company_name='Pay shop',image='ad.jpg',description='Banner');r=self.record(status='paid',plan='home_ad',ad=ad)
  with self.assertRaises(ValueError):approve(r,self.admin)
  ad.creative_image='ready.jpg';ad.save();approve(r,self.admin);ad.refresh_from_db();self.assertEqual(ad.status,'pending')
 def test_pending_does_not_pay_refund_cannot_reopen(self):
  r=self.record();data=self.payment(r);data['status']='authorized';record_capture(r.order_id,data);r.refresh_from_db();self.assertEqual(r.status,'created')
  r.status='refunded';r.save();data['status']='captured';record_capture(r.order_id,data);r.refresh_from_db();self.assertEqual(r.status,'refunded')

 def test_combo_ownership_and_product_offer_activation(self):
  from .models import LocalOffer
  products=[self.product]+[Product.objects.create(shop=self.shop,name='Extra '+str(n),image='x.jpg') for n in range(2)]
  offer=LocalOffer.objects.create(owner=self.owner,business_name=self.shop.company_name,title='Sale',discount_text='10% OFF')
  self.api.order.create.return_value={'id':'order_combo','amount':49900,'currency':'INR'}
  self.assertEqual(self.post('/api/create-order',{'plan':'combo','products':[p.pk for p in products],'offer':offer.pk}).status_code,200)
  r=PromotionPayment.objects.get();r.status='paid';r.is_test=False;r.save();approve(r,self.admin)
  self.assertEqual(sponsored(Product.objects.all()).filter(is_sponsored=True).count(),3)
  self.assertTrue(sponsored(LocalOffer.objects.all()).get(pk=offer.pk).is_sponsored)
 def test_live_banner_publish_and_refund_removes(self):
  from .payment_workflow import record_refund
  ad=AdPost.objects.create(user=self.owner,company_name='Pay shop',image='ad.jpg',creative_image='ready.jpg',description='Banner')
  r=self.record(status='paid',plan='product_ad',ad=ad,is_test=False,payment_id='pay_banner');approve(r,self.admin)
  ad.refresh_from_db();self.assertEqual(ad.status,'approved');self.assertEqual(ad.placement,'products');self.assertEqual((ad.expires_at-ad.starts_at).days,29)
  payment={'id':r.payment_id,'order_id':r.order_id,'amount_refunded':r.amount};record_refund(r,payment)
  ad.refresh_from_db();self.assertEqual(ad.status,'removed')
 def test_live_payments_need_webhook_configuration(self):
  with override_settings(RAZORPAY_KEY_ID='rzp_live_fake',RAZORPAY_WEBHOOK_SECRET=''):
   self.assertEqual(self.post('/api/create-order',{'plan':'shop'}).status_code,503)
  self.assertFalse(PromotionPayment.objects.exists())
