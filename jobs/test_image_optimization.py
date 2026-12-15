from io import BytesIO
import random
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image
from .image_optimization import optimize_upload


class UploadOptimizationTests(SimpleTestCase):
    def upload(self, image, fmt='PNG', **kwargs):
        output = BytesIO()
        image.save(output, format=fmt, **kwargs)
        return SimpleUploadedFile('photo.' + fmt.lower(), output.getvalue())

    def test_large_photo_size_and_aspect_ratio(self):
        image = Image.frombytes('RGB', (1800, 1200), random.Random(7).randbytes(1800 * 1200 * 3))
        optimized = optimize_upload(self.upload(image))
        self.assertLessEqual(optimized.size, 500 * 1024)
        with Image.open(optimized) as result:
            self.assertEqual(result.format, 'WEBP')
            self.assertLessEqual(max(result.size), 1600)
            self.assertAlmostEqual(result.width / result.height, 1.5, places=2)

    def test_logo_transparency_and_small_image_not_upscaled(self):
        optimized = optimize_upload(self.upload(Image.new('RGBA', (120, 80), (220, 40, 10, 0))), max_edge=640)
        with Image.open(optimized) as result:
            self.assertEqual(result.size, (120, 80))
            self.assertEqual(result.getpixel((0, 0))[3], 0)

    def test_orientation_applied_and_metadata_removed(self):
        image = Image.new('RGB', (80, 40), 'red')
        exif = Image.Exif(); exif[274] = 6; exif[315] = 'Private photographer'
        optimized = optimize_upload(self.upload(image, 'JPEG', exif=exif))
        with Image.open(optimized) as result:
            self.assertEqual(result.size, (40, 80))
            self.assertFalse(result.getexif())

    def test_invalid_upload_rejected(self):
        with self.assertRaises(ValidationError):
            optimize_upload(SimpleUploadedFile('bad.jpg', b'not an image'))

    def test_existing_media_reference_is_unchanged(self):
        self.assertEqual(optimize_upload('products/existing.jpg'), 'products/existing.jpg')
        self.assertIs(optimize_upload(False), False)
