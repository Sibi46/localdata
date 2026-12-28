"""Standard Checkout. Prices are server-owned; verification does not activate ads."""
import json
import uuid
import razorpay
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.db import transaction
from django.core.paginator import Paginator
from django.contrib import messages
from .models import PromotionPayment, PaymentWebhookEvent
from .payment_workflow import TargetsForm, record_capture, record_refund, approve
from .pilot_admin import private
from .admin_activity import record_activity
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache
from django.contrib.auth.decorators import login_required

PLANS = {'membership': ('Shop registration / renewal (3 months)',34900), 'shop': ('Shop promotion',29900), 'product':('Product promotion',9900),
         'home_ad':('Home banner ad',49900), 'product_ad':('Products banner ad',39900),
         'offer':('Offer promotion',7900), 'combo':('Combo promotion',49900)}

def client():
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise ValueError('Payments unavailable.')
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID,settings.RAZORPAY_KEY_SECRET), timeout=15)

def body(request):
    value=json.loads(request.body)
    if not isinstance(value,dict): raise ValueError()
    return value

@login_required
@never_cache
def checkout(request):
    from .shop_membership import summary
    form=TargetsForm(user=request.user,plans=PLANS)
    form.initial['plan']=request.GET.get('plan') or ('membership' if form.company and form.company.membership_required else 'shop')
    ad_id=request.GET.get('ad','')
    if ad_id.isascii() and ad_id.isdigit() and len(ad_id)<=18:
        ad=form.fields['ad'].queryset.filter(pk=ad_id).first()
        if ad:
            form.initial['ad']=ad.pk
            form.initial['plan']='product_ad' if ad.placement=='products' else 'home_ad'
    membership=summary(form.company) if form.company else None
    history=list(request.user.promotion_payments.order_by('-pk')[:30])
    for payment in history:
        payment.plan_label=PLANS.get(payment.plan,(payment.plan,0))[0]
    return render(request,'payments/checkout.html',{'form':form,
        'membership':membership, 'history':history,
        'test_mode':settings.RAZORPAY_KEY_ID.startswith('rzp_test_')})


@require_POST
@never_cache
def create_order(request):
    if not request.user.is_authenticated: return JsonResponse({'error':'Sign in first.'},status=401)
    try:
        data=body(request)
        plan=data.get('plan')
        if not isinstance(plan,str) or plan not in PLANS: raise ValueError()
        form=TargetsForm(data,user=request.user,plans=PLANS)
        if not form.is_valid():
            return JsonResponse({'error':' '.join(str(e) for errors in form.errors.values() for e in errors)},status=400)
        amount=PLANS[plan][1]
        if 'amount' in data and (type(data['amount']) is not int or data['amount']<100 or data['amount']!=amount): raise ValueError()
        if data.get('currency','INR')!='INR': raise ValueError()
    except (ValueError,TypeError): return JsonResponse({'error':'Select a valid plan and amount (minimum 100 paise).'},status=400)
    if not settings.RAZORPAY_KEY_ID.startswith('rzp_test_') and not settings.RAZORPAY_WEBHOOK_SECRET:
        return JsonResponse({'error':'Live payments are not enabled yet.'},status=503)
    from django.core.cache import cache
    rate_key='payment-orders:'+str(request.user.pk)
    cache.add(rate_key,0,60)
    if cache.incr(rate_key)>5:
        return JsonResponse({'error':'Too many payment attempts. Wait one minute.'},status=429)
    record=PromotionPayment.objects.create(user=request.user,company=form.company,plan=plan,amount=amount,
        receipt=uuid.uuid4().hex,offer=form.cleaned_data.get('offer'),ad=form.cleaned_data.get('ad'),
        is_test=settings.RAZORPAY_KEY_ID.startswith('rzp_test_'))
    record.products.set(form.cleaned_data['products'])
    try:
        order=client().order.create(data={'amount':amount,'currency':'INR','receipt':record.receipt,'notes':{'user_id':str(request.user.pk),'plan':plan}})
        if order.get('amount')!=amount or order.get('currency')!='INR':
            raise ValueError('Order mismatch')
        record.order_id=order['id'];record.status='created';record.save(update_fields=['order_id','status'])
        return JsonResponse({'order_id':order['id'],'amount':amount,'currency':'INR','key_id':settings.RAZORPAY_KEY_ID})
    except razorpay.errors.BadRequestError as error:
        record.status='failed';record.save(update_fields=['status'])
        if 'auth' in str(error).lower():
            return JsonResponse({'error':'Razorpay keys were rejected. Update the matching Test Key ID and Secret, then restart the server.'},status=401)
        return JsonResponse({'error':'Payment provider rejected the order. Please contact support.'},status=500)
    except Exception:
        return JsonResponse({'error':'Order status uncertain. Contact support before retrying.'},status=500)

@require_POST
@never_cache
def verify_payment(request):
    if not request.user.is_authenticated: return JsonResponse({'error':'Sign in first.'},status=401)
    try:
        data=body(request)
        fields=('razorpay_order_id','razorpay_payment_id','razorpay_signature')
        if any(not isinstance(data.get(k),str) or not 1<=len(data[k])<=200 for k in fields): raise ValueError()
        api=client()
        saved=PromotionPayment.objects.get(order_id=data['razorpay_order_id'],user=request.user)
        order=api.order.fetch(saved.order_id)
        notes=order.get('notes') or {}
        if notes.get('user_id')!=str(request.user.pk): raise ValueError()
        api.utility.verify_payment_signature({**{k:data[k] for k in fields},'razorpay_order_id':order['id']})
        payment=api.payment.fetch(data['razorpay_payment_id'])
        if payment.get('order_id')!=order['id'] or payment.get('amount')!=order['amount'] or payment.get('currency')!=order['currency']: raise ValueError()
        saved=record_capture(saved.order_id,payment,user=request.user)
        captured=saved.status in ('paid','active','rejected')
        message=('Shop plan confirmed. Valid for 3 months.' if saved.plan=='membership' else 'Payment confirmed. Promotion requires admin review.') if captured else 'Payment verification received; capture pending.'
        if captured:
            messages.success(request,message,extra_tags='payment-confirmed'+(' membership-payment' if saved.plan=='membership' else ''))
        return JsonResponse({'success':True,'paid':captured,'status':'captured' if captured else 'pending','message':message})
    except (ValueError,TypeError,PromotionPayment.DoesNotExist,razorpay.errors.SignatureVerificationError):
        return JsonResponse({'error':'Invalid payment verification.'},status=400)
    except Exception:
        return JsonResponse({'error':'Unable to verify payment. Please contact support before paying again.'},status=500)


@private
def admin_payments(request):
    records=PromotionPayment.objects.select_related('user','company','offer','ad').prefetch_related('products').order_by('-pk')
    shop_id=request.GET.get('shop','')
    if shop_id.isascii() and shop_id.isdigit() and len(shop_id)<=18:
        records=records.filter(company_id=int(shop_id))
    else:
        shop_id=''
    return render(request,'payments/admin.html',{'tab':'payments','payment_shop_filter':shop_id,
        'payments':Paginator(records,30).get_page(request.GET.get('page'))})


@private
@require_POST
def review_payment(request, pk):
    with transaction.atomic():
        record=get_object_or_404(PromotionPayment.objects.select_for_update().select_related('user','offer'),pk=pk)
        action=request.POST.get('action')
        try:
            if action=='approve':
                approve(record,request.user)
            elif action=='reject' and record.status in ('paid','active'):
                note=request.POST.get('note','').strip()[:500]
                if not note: raise ValueError('Enter the rejection reason.')
                record.status='rejected';record.review_note=note;record.reviewed_by=request.user
                record.save(update_fields=['status','review_note','reviewed_by'])
            else:
                raise ValueError('Payment already reviewed or action invalid.')
            record_activity(request.user,'payments',action,record.pk,record.plan,details={'test':record.is_test})
            messages.success(request,'Review saved.' if not record.is_test else 'Test review saved; public listings unchanged.')
        except ValueError as error:
            messages.error(request,str(error))
    return redirect('admin_payments')


@private
@require_POST
def refund_payment(request, pk):
    # Persist a one-shot guard before contacting Razorpay; uncertain refunds require reconciliation.
    with transaction.atomic():
        record=get_object_or_404(PromotionPayment.objects.select_for_update(),pk=pk,status='rejected')
        if record.refund_requested:
            messages.error(request,'Refund already requested. Reconcile or check Razorpay before further action.')
            return redirect('admin_payments')
        record.refund_requested=True;record.save(update_fields=['refund_requested'])
    try:
        api=client()
        payment=api.payment.fetch(record.payment_id)
        remaining=record.amount-int(payment.get('amount_refunded',0))
        if remaining>0:
            # Razorpay handles refund speed; promotion remains rejected until fully refunded.
            api.payment.refund(record.payment_id,{'amount':remaining,'receipt':'refund_'+str(record.pk)})
        else:
            with transaction.atomic():
                locked=PromotionPayment.objects.select_for_update().get(pk=record.pk)
                record_refund(locked,payment)
        record_activity(request.user,'payments','refund_requested',record.pk,record.plan)
        messages.success(request,'Refund requested. Webhook/reconciliation confirms completion.')
    except Exception:
        messages.error(request,'Refund status uncertain. Check Razorpay refunds before retrying.')
    return redirect('admin_payments')


@private
@require_POST
def reconcile_payment(request, pk):
    record=get_object_or_404(PromotionPayment,pk=pk)
    try:
        api=client()
        if record.payment_id:
            payment=api.payment.fetch(record.payment_id)
            with transaction.atomic():
                record=PromotionPayment.objects.select_for_update().get(pk=record.pk)
                if int(payment.get('amount_refunded',0))>=record.amount:
                    record_refund(record,payment)
                else: record_capture(record.order_id,payment)
        else:
            for payment in api.order.payments(record.order_id).get('items',[]):
                if payment.get('status')=='captured': record_capture(record.order_id,payment)
        messages.success(request,'Payment status checked.')
    except Exception:
        messages.error(request,'Status unavailable. Retry later; do not ask the owner to pay again.')
    return redirect('admin_payments')
