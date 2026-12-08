"""Private saved products with idempotent add/remove actions."""
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from .account import safe_return
from .models import ProductWishlist
from .shop import public_products


@never_cache
@login_required
@require_GET
def index(request):
    products = public_products().filter(wishlist_entries__user=request.user).order_by(
        '-wishlist_entries__created_at', '-wishlist_entries__pk')
    return render(request, 'shop/wishlist.html', {'products': products})


@never_cache
@login_required
@require_POST
def update(request, pk):
    desired = request.POST.get('saved')
    if desired not in ('0', '1'):
        return JsonResponse({'error':'Choose save or remove.'}, status=400)
    if desired == '1':
        product = get_object_or_404(public_products(), pk=pk)
        ProductWishlist.objects.get_or_create(user=request.user, product=product)
    else:
        # A hidden/deleted product must never prevent removing a saved entry.
        ProductWishlist.objects.filter(user=request.user, product_id=pk).delete()
    if request.headers.get('Accept') == 'application/json':
        return JsonResponse({'product':pk, 'saved':desired == '1'})
    messages.success(request, 'Saved to wishlist.' if desired == '1' else 'Removed from wishlist.')
    return redirect(safe_return(request, '/wishlist/'))
