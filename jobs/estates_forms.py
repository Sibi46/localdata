from django import forms
from django.core.exceptions import ValidationError
from .estates_models import EstateListing
from uuid import uuid4


def check_upload(image):
    if image and (image.size > 2*1024*1024 or image.image.format not in {'JPEG','PNG','WEBP'}
                  or image.image.width*image.image.height > 40000000):
        raise ValidationError('Use a JPG, PNG or WebP image under 2 MB.')
    return image


class PhotosInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class FivePhotosField(forms.ImageField):
    widget = PhotosInput(attrs={'accept':'image/jpeg,image/png,image/webp','data-estate-photos':''})

    def clean(self, data, initial=None):
        if not data:
            if self.required:
                raise ValidationError('Upload exactly 5 property photos.')
            return []
        files = data if isinstance(data,(list,tuple)) else [data]
        if len(files) != 5:
            raise ValidationError('Upload exactly 5 property photos.')
        return [check_upload(super(FivePhotosField,self).clean(item)) for item in files]


class EstateForm(forms.ModelForm):
    submission_id = forms.UUIDField(widget=forms.HiddenInput)
    contact_phone = forms.RegexField(r'^[6-9][0-9]{9}$', label='Contact mobile', max_length=10,
        widget=forms.TextInput(attrs={'type':'tel','inputmode':'tel'}))
    selfie = forms.ImageField(label='Your selfie (private)', widget=forms.FileInput(
        attrs={'accept':'image/jpeg,image/png,image/webp','capture':'user'}))
    id_document = forms.ImageField(label='Government ID image (private)', widget=forms.FileInput(
        attrs={'accept':'image/jpeg,image/png,image/webp'}))
    property_photos = FivePhotosField(label='5 property photos', help_text='Entrance, access road, full view and surroundings. Exactly 5 photos; under 2 MB each.')
    owner_declaration = forms.BooleanField(label='I am the property owner, not a broker.')
    privacy_consent = forms.BooleanField(label='I agree to private identity review and a verification call. My selfie and ID will not be public.')
    revision = forms.IntegerField(widget=forms.HiddenInput, required=False)

    class Meta:
        model = EstateListing
        fields = ['title','seller_name','contact_phone','property_type','deal','city','address','landmark',
            'area','area_unit','price','description','latitude','longitude','show_exact_location','id_type']
        labels = {'seller_name':'Owner name','city':'City / village','area':'Property size','price':'Price (INR)',
            'id_type':'Government ID type','show_exact_location':'Show exact location and directions to buyers'}
        widgets = {'description':forms.Textarea(attrs={'rows':4}),
            'latitude':forms.NumberInput(attrs={'step':'0.000001'}),
            'longitude':forms.NumberInput(attrs={'step':'0.000001'})}

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['submission_id'].initial = self.instance.submission_id if self.instance.pk else uuid4()
        if self.instance.pk:
            for key in ['selfie','id_document','property_photos']:
                self.fields[key].required = False
            self.fields['revision'].initial = self.instance.revision
        for field in self.fields.values():
            if isinstance(field, forms.ImageField):
                field.help_text = (field.help_text+' ' if field.help_text else '') + 'JPG, PNG or WebP. Under 2 MB. Combined upload maximum 10 MB.'

    def clean_selfie(self):
        return check_upload(self.cleaned_data.get('selfie'))

    def clean_id_document(self):
        return check_upload(self.cleaned_data.get('id_document'))

    def clean(self):
        data = super().clean()
        if sum(item.size for key in self.files for item in self.files.getlist(key) if item) > 10*1024*1024:
            raise ValidationError('Combined uploads must be under 10 MB. Reduce photo sizes.')
        return data


class EstateReviewForm(forms.Form):
    revision = forms.IntegerField(widget=forms.HiddenInput)
    decision = forms.ChoiceField(choices=[('approve','Approve and publish'),('changes','Request changes'),
        ('reject','Reject'),('allow_extra','Allow extra listing request')])
    call_confirmed = forms.BooleanField(required=False, label='I called the seller and reviewed the listing, selfie and ID.')
    note = forms.CharField(required=False, max_length=2000, widget=forms.Textarea(attrs={'rows':3}),label='Review note / reason')

    def clean(self):
        data = super().clean()
        if data.get('decision') == 'approve' and not data.get('call_confirmed'):
            self.add_error('call_confirmed','Confirm the seller call and document review before approval.')
        if data.get('decision') in ('changes','reject') and not data.get('note','').strip():
            self.add_error('note','Enter a reason for the seller.')
        return data
