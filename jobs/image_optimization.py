"""Normalize new catalog uploads without rewriting existing media files."""
from io import BytesIO
from pathlib import Path
import warnings

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile, UploadedFile
from PIL import Image, ImageOps, UnidentifiedImageError


def optimize_upload(upload, *, max_edge=1600, target_bytes=500 * 1024):
    if not isinstance(upload, UploadedFile):
        return upload
    try:
        upload.seek(0)
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(upload) as source:
                if source.format not in {'JPEG', 'PNG', 'WEBP'}:
                    raise ValidationError('Choose a JPG, PNG, or WebP image.')
                if source.width * source.height > 40_000_000:
                    raise ValidationError('Choose a photo with fewer than 40 million pixels.')
                image = ImageOps.exif_transpose(source)
                image = image.convert('RGBA' if 'A' in image.getbands() or 'transparency' in image.info else 'RGB')
                image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
                # Fresh pixel image prevents EXIF/GPS or other embedded metadata being retained.
                clean = Image.new(image.mode, image.size)
                clean.paste(image)
                for attempt in range(8):
                    output = BytesIO()
                    clean.save(output, format='WEBP', quality=max(65, 85 - attempt * 4), method=4)
                    if output.tell() <= target_bytes:
                        break
                    if attempt >= 2:
                        clean = clean.resize((max(1, round(clean.width * .85)), max(1, round(clean.height * .85))), Image.Resampling.LANCZOS)
                if output.tell() > target_bytes:
                    raise ValidationError('This photo is too large. Choose a smaller photo.')
        return SimpleUploadedFile(Path(upload.name).stem[:80] + '.webp', output.getvalue(), content_type='image/webp')
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise ValidationError('This image could not be opened. Choose a JPG, PNG, or WebP image.') from exc
    finally:
        upload.seek(0)
