"""Owner-direct property listings. All uploads live outside public media."""
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from pathlib import Path
from uuid import uuid4


class EstateStorage(FileSystemStorage):
    @property
    def base_location(self):
        return settings.ESTATES_PRIVATE_ROOT

    @property
    def location(self):
        return str(Path(self.base_location).resolve())


def estate_storage():
    return EstateStorage(file_permissions_mode=0o600, directory_permissions_mode=0o700)


class EstateListing(models.Model):
    TYPES = [('land','Land'), ('house','House / flat'), ('shop','Shop / commercial')]
    DEALS = [('sale','For sale'), ('rent','For rent')]
    STATUSES = [('pending','Waiting for admin review'), ('extra','Extra listing request'),
        ('changes','Changes requested'), ('approved','Published'), ('rejected','Not approved'),
        ('hidden','Hidden'), ('sold','Sold'), ('rented','Rented')]
    IDS = [('driving','Driving Licence'), ('voter','Voter ID'), ('passport','Passport'),
           ('aadhaar_masked','Masked Aadhaar'), ('other','Other government ID')]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='estate_listings')
    submission_id = models.UUIDField(default=uuid4)
    title = models.CharField(max_length=150)
    seller_name = models.CharField(max_length=150)
    contact_phone = models.CharField(max_length=10)
    property_type = models.CharField(max_length=10, choices=TYPES)
    deal = models.CharField(max_length=6, choices=DEALS)
    city = models.CharField(max_length=100)
    address = models.CharField(max_length=500)
    landmark = models.CharField(max_length=150)
    area = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)])
    area_unit = models.CharField(max_length=10, choices=[('sqft','sq ft'),('cent','cent'),('acre','acre')])
    price = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0.01)])
    description = models.TextField(max_length=3000)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, validators=[MinValueValidator(-90),MaxValueValidator(90)])
    longitude = models.DecimalField(max_digits=9, decimal_places=6, validators=[MinValueValidator(-180),MaxValueValidator(180)])
    show_exact_location = models.BooleanField(default=False)
    id_type = models.CharField(max_length=20, choices=IDS)
    selfie = models.FileField(storage=estate_storage, upload_to='selfies/')
    id_document = models.FileField(storage=estate_storage, upload_to='identity/')
    consent_at = models.DateTimeField()
    status = models.CharField(max_length=12, choices=STATUSES, default='pending', db_index=True)
    uses_extra_slot = models.BooleanField(default=False)
    extra_authorized = models.BooleanField(default=False)
    admin_note = models.TextField(blank=True, max_length=2000)
    call_confirmed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='reviewed_estates')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at','-pk']
        constraints = [
            models.UniqueConstraint(fields=['owner','submission_id'],name='estate_unique_submission'),
            models.CheckConstraint(condition=models.Q(area__gt=0), name='estate_area_positive'),
            models.CheckConstraint(condition=models.Q(price__gt=0), name='estate_price_positive'),
            models.CheckConstraint(condition=models.Q(latitude__gte=-90,latitude__lte=90), name='estate_latitude_range'),
            models.CheckConstraint(condition=models.Q(longitude__gte=-180,longitude__lte=180), name='estate_longitude_range'),
        ]

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('estate_detail', args=[self.pk])

    @property
    def directions_url(self):
        if not self.show_exact_location:
            return ''
        from urllib.parse import urlencode
        return 'https://www.google.com/maps/dir/?' + urlencode({'api':1,
            'destination':f'{self.latitude},{self.longitude}'})


class EstatePhoto(models.Model):
    listing = models.ForeignKey(EstateListing, on_delete=models.CASCADE, related_name='photos')
    image = models.FileField(storage=estate_storage, upload_to='photos/')
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ['position']
        constraints = [models.UniqueConstraint(fields=['listing','position'], name='estate_unique_photo_position'),
            models.CheckConstraint(condition=models.Q(position__gte=1,position__lte=5), name='estate_photo_position_range')]


# FileField deletion is explicit, including cascades from account deletion.
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.db import transaction

@receiver(post_delete, sender=EstatePhoto)
def remove_estate_photo(sender, instance, **kwargs):
    from .estates import erase
    files = [(instance.image.storage, instance.image.name)]
    transaction.on_commit(lambda: erase(files))

@receiver(post_delete, sender=EstateListing)
def remove_estate_identity(sender, instance, **kwargs):
    from .estates import erase
    files = [(instance.selfie.storage, instance.selfie.name),
             (instance.id_document.storage, instance.id_document.name)]
    transaction.on_commit(lambda: erase(files))
