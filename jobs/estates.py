"""Owner-direct listings, private verification media and call-based admin review."""
from io import BytesIO
from uuid import uuid4
import logging
from PIL import Image, ImageOps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Prefetch
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from .models import User, UserNotification
from .estates_models import EstateListing, EstatePhoto
from .estates_forms import EstateForm, EstateReviewForm
from .pilot_admin import private, is_superadmin
from .admin_activity import record_activity

logger = logging.getLogger(__name__)
ACTIVE = ['pending','changes','approved','extra']


def public_listings():
    return EstateListing.objects.filter(status='approved',owner__is_active=True).select_related('owner')


def clean_file(upload):
    upload.seek(0)
    with Image.open(upload) as original:
        image = ImageOps.exif_transpose(original).convert('RGB')
        image.thumbnail((2000,2000))
        stream = BytesIO(); image.save(stream, format='JPEG', quality=88)
    return ContentFile(stream.getvalue(), name=uuid4().hex+'.jpg')


def save_image(field, upload, written):
    file = clean_file(upload)
    field.save(file.name, file, save=False)
    written.append((field.storage,field.name))


def erase(files):
    for storage, name in files:
        if name:
            try:
                storage.delete(name)
            except OSError:
                logger.exception('Could not remove an estate review upload')


@login_required
@require_GET
def browse(request):
    query = request.GET.get('q','').strip()[:150]
    kind = request.GET.get('type','')
    deal = request.GET.get('deal','')
    records = public_listings().prefetch_related(Prefetch('photos',queryset=EstatePhoto.objects.filter(position=1)))
    if query:
        records = records.filter(Q(title__icontains=query)|Q(city__icontains=query)|Q(landmark__icontains=query))
    if kind in dict(EstateListing.TYPES): records = records.filter(property_type=kind)
    if deal in dict(EstateListing.DEALS): records = records.filter(deal=deal)
    return render(request,'estates/browse.html',{'page':Paginator(records,24).get_page(request.GET.get('page')),
        'q':query,'kind':kind,'deal':deal,'types':EstateListing.TYPES,'deals':EstateListing.DEALS})


@never_cache
@login_required
@require_GET
def detail(request, pk):
    listing = get_object_or_404(EstateListing.objects.select_related('owner').prefetch_related('photos'),pk=pk)
    own = listing.owner_id == request.user.pk
    admin = is_superadmin(request.user)
    if not own and not admin and (listing.status != 'approved' or not listing.owner.is_active):
        raise Http404
    return render(request,'estates/detail.html',{'listing':listing,'is_owner':own,'is_estate_admin':admin})


@never_cache
@login_required
@require_GET
def mine(request):
    records = EstateListing.objects.filter(owner=request.user).prefetch_related('photos')
    free_used = records.filter(status__in=ACTIVE,uses_extra_slot=False).count()
    return render(request,'estates/mine.html',{'listings':records,'free_used':free_used})


@never_cache
@login_required
@require_http_methods(['GET','POST'])
def submit(request, pk=None):
    current = get_object_or_404(EstateListing,pk=pk,owner=request.user) if pk else None
    form = EstateForm(request.POST if request.method=='POST' else None,
        request.FILES if request.method=='POST' else None,instance=current,
        initial={'seller_name':request.user.get_full_name(),'contact_phone':request.user.phone,'city':request.user.city})
    if request.method=='POST' and form.is_valid():
        written=[]; old_files=[]; committed=False
        try:
            with transaction.atomic():
                owner = User.objects.select_for_update().get(pk=request.user.pk)
                if not pk and EstateListing.objects.filter(owner=owner,submission_id=form.cleaned_data['submission_id']).exists():
                    return redirect('estate_mine')
                listing = get_object_or_404(EstateListing.objects.select_for_update(),pk=pk,owner=owner) if pk else None
                if listing and form.cleaned_data.get('revision') != listing.revision:
                    form.add_error(None,'This listing changed. Reload before submitting again.')
                records = EstateListing.objects.filter(owner=owner,status__in=ACTIVE)
                if pk: records=records.exclude(pk=pk)
                needs_extra = records.filter(uses_extra_slot=False).count() >= 3
                authorized = bool(listing and listing.uses_extra_slot and listing.extra_authorized)
                if needs_extra and not authorized and records.filter(status='extra').exists():
                    form.add_error(None,'An extra listing request is already waiting for review.')
                if not form.errors:
                    if listing is None: listing=EstateListing(owner=owner,consent_at=timezone.now(),
                        submission_id=form.cleaned_data['submission_id'])
                    for field in EstateForm.Meta.fields:
                        setattr(listing,field,form.cleaned_data[field])
                    listing.uses_extra_slot = needs_extra or authorized
                    listing.extra_authorized = authorized
                    listing.status = 'extra' if listing.uses_extra_slot and not authorized else 'pending'
                    listing.admin_note=''; listing.call_confirmed_at=None
                    listing.reviewed_at=None; listing.reviewed_by=None
                    listing.consent_at=timezone.now(); listing.revision += 1
                    for name in ['selfie','id_document']:
                        upload=form.cleaned_data.get(name)
                        if upload:
                            previous=getattr(listing,name)
                            if previous.name:old_files.append((previous.storage,previous.name))
                            save_image(getattr(listing,name),upload,written)
                    listing.save()
                    if form.cleaned_data['property_photos']:
                        listing.photos.all().delete()
                        for position, upload in enumerate(form.cleaned_data['property_photos'],1):
                            photo=EstatePhoto(listing=listing,position=position)
                            save_image(photo.image,upload,written); photo.save()
                    transaction.on_commit(lambda:erase(old_files))
                    UserNotification.objects.create(user=owner,title='Local Estates submission received',
                        message='Your extra listing request is waiting for permission. No payment has been collected.' if listing.status=='extra'
                            else 'Your property is waiting for admin review. The admin will contact you before approval.',
                        link=listing.get_absolute_url())
            committed=True
            if not form.errors:
                messages.success(request,'Property submitted for review. It is not public yet.')
                return redirect('estate_mine')
        except Exception:
            if not committed:erase(written)
            raise
    return render(request,'estates/form.html',{'form':form,'listing':current})


@login_required
@require_POST
def change_status(request,pk):
    with transaction.atomic():
        listing=get_object_or_404(EstateListing.objects.select_for_update(),pk=pk,owner=request.user)
        action=request.POST.get('action')
        if action=='delete':
            listing.delete()
            messages.success(request,'Property and its uploads deleted.')
        elif action in ('hidden','sold','rented'):
            if action in ('sold','rented') and action != ('sold' if listing.deal=='sale' else 'rented'):
                raise Http404
            listing.status=action;listing.revision+=1
            listing.save(update_fields=['status','revision','updated_at'])
            messages.success(request,'Property status updated.')
        else:raise Http404
    return redirect('estate_mine')


@never_cache
@login_required
@require_GET
def media(request,pk,kind):
    listing=get_object_or_404(EstateListing.objects.select_related('owner'),pk=pk)
    privileged=listing.owner_id==request.user.pk or is_superadmin(request.user)
    if kind in ('selfie','identity'):
        if not privileged:raise Http404
        field=listing.selfie if kind=='selfie' else listing.id_document
        if is_superadmin(request.user):record_activity(request.user,'estates','view_private_proof',pk,details={'kind':kind})
    elif kind in ('photo1','photo2','photo3','photo4','photo5'):
        if not privileged and (listing.status!='approved' or not listing.owner.is_active):raise Http404
        field=get_object_or_404(EstatePhoto,listing=listing,position=int(kind[-1])).image
    else:raise Http404
    try:file=field.storage.open(field.name,'rb')
    except (OSError,ValueError):raise Http404
    response=FileResponse(file,content_type='image/jpeg')
    response['Cache-Control']='private, no-store'
    response['X-Content-Type-Options']='nosniff'
    response['Content-Security-Policy']="default-src 'none'; sandbox"
    response['X-Robots-Tag']='noindex, nofollow'
    return response


@private
@require_GET
def admin_list(request):
    status=request.GET.get('status','pending')
    records=EstateListing.objects.select_related('owner')
    if status in dict(EstateListing.STATUSES):records=records.filter(status=status)
    query=request.GET.get('q','').strip()[:150]
    if query:records=records.filter(Q(title__icontains=query)|Q(city__icontains=query)|Q(seller_name__icontains=query)|Q(contact_phone__icontains=query))
    return render(request,'estates/admin_list.html',{'tab':'estates','page':Paginator(records,30).get_page(request.GET.get('page')),
        'statuses':EstateListing.STATUSES,'status':status,'q':query})


@private
@require_http_methods(['GET','POST'])
def admin_review(request,pk):
    listing=get_object_or_404(EstateListing.objects.select_related('owner').prefetch_related('photos'),pk=pk)
    form=EstateReviewForm(request.POST if request.method=='POST' else None,initial={'revision':listing.revision})
    if request.method=='POST' and form.is_valid():
        with transaction.atomic():
            listing=EstateListing.objects.select_for_update().get(pk=pk)
            decision=form.cleaned_data['decision']
            if listing.revision!=form.cleaned_data['revision']:
                form.add_error(None,'Listing changed. Reload and review the current version.')
            elif not listing.owner.is_active:
                form.add_error(None,'The seller account is inactive.')
            elif decision=='allow_extra' and listing.status!='extra':
                form.add_error(None,'This listing is not waiting for extra-slot permission.')
            elif decision=='approve' and (listing.status!='pending' or (listing.uses_extra_slot and not listing.extra_authorized)):
                form.add_error(None,'Only a pending listing with available permission can be approved.')
            elif decision=='approve' and (listing.photos.count()!=5 or not listing.selfie or not listing.id_document):
                form.add_error(None,'Five photos, a selfie and government ID are required.')
            elif decision in ('reject','changes') and listing.status not in ('pending','extra','approved','changes'):
                form.add_error(None,'This listing cannot be reviewed in its current state.')
            if not form.errors:
                before=listing.status
                if decision=='allow_extra':listing.extra_authorized=True;listing.status='pending'
                else:listing.status={'approve':'approved','changes':'changes','reject':'rejected'}[decision]
                listing.admin_note=form.cleaned_data['note'].strip()
                listing.reviewed_by=request.user;listing.reviewed_at=timezone.now()
                listing.call_confirmed_at=timezone.now() if decision=='approve' else None
                listing.revision+=1;listing.save()
                record_activity(request.user,'estates',decision,listing.pk,listing.title,
                    details={'before':before,'after':listing.status,'revision':listing.revision})
                UserNotification.objects.create(user=listing.owner,title='Local Estates: '+listing.get_status_display(),
                    message=listing.admin_note or ('Your property is now published.' if decision=='approve'
                        else 'Your listing review has been updated. Open your listing for details.'),link=listing.get_absolute_url())
                messages.success(request,'Property review saved.')
                return redirect('estate_admin_review',pk=pk)
    return render(request,'estates/admin_review.html',{'tab':'estates','listing':listing,'form':form})


@login_required
@require_GET
def photo(request, pk, position):
    if position not in range(1,6):
        raise Http404
    return media(request,pk,'photo'+str(position))
