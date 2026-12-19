"""Signed provider events; duplicate deliveries never extend a promotion."""
import json
from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from .models import PromotionPayment, PaymentWebhookEvent
from .payment_workflow import record_capture, record_refund
from .payments import client


@csrf_exempt
@require_POST
def webhook(request):
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret:
        return JsonResponse({'error':'Webhook unavailable.'},status=503)
    if len(request.body)>262144:
        return JsonResponse({'error':'Payload too large.'},status=413)
    try:
        raw=request.body.decode('utf-8')
        signature=request.headers.get('X-Razorpay-Signature','')
        client().utility.verify_webhook_signature(raw,signature,secret)
        data=json.loads(raw)
        event_id=request.headers.get('X-Razorpay-Event-Id','')
        if not isinstance(data,dict) or not 1<=len(event_id)<=100:
            raise ValueError()
    except Exception:
        return JsonResponse({'error':'Invalid webhook.'},status=400)
    kind=data.get('event','')
    if kind not in ('payment.captured','order.paid','refund.processed'):
        return JsonResponse({'received':True})
    try:
        with transaction.atomic():
            event,created=PaymentWebhookEvent.objects.get_or_create(event_id=event_id,defaults={'event_type':kind})
            if not created: return JsonResponse({'received':True})
            if kind=='refund.processed':
                refund=data['payload']['refund']['entity']
                record=PromotionPayment.objects.select_for_update().get(payment_id=refund['payment_id'])
                # Fetch cumulative refund amount, including partial/multiple refunds.
                payment=client().payment.fetch(record.payment_id)
                record_refund(record,payment)
            else:
                payment=data['payload']['payment']['entity']
                record=PromotionPayment.objects.select_for_update().get(order_id=payment['order_id'])
                record_capture(record.order_id,payment)
        return JsonResponse({'received':True})
    except (KeyError,ValueError,TypeError):
        return JsonResponse({'error':'Invalid event.'},status=400)
    except Exception:
        # Transient races/database failures must be retried by the provider.
        return JsonResponse({'error':'Please retry delivery.'},status=503)
