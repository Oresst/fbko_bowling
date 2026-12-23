from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import SimpleTestCase, TestCase, override_settings

from . import storage
from .models import CoverTemplate, Document, DocumentType, Photo, Tournament


def jpeg():
    return SimpleUploadedFile('Фото.jpg', b'\xff\xd8\xff\xe0')


@override_settings(MINIO_PUBLIC_URL='https://files.example.org')
class FileStorageTests(SimpleTestCase):
    @patch('apps.core.storage._client')
    def test_pdf_paths(self, client):
        for kind in DocumentType:
            file = SimpleUploadedFile('Правила.PDF', b'%PDF-1.7')
            key = storage.upload_document(file, document_type=kind, year=2026)
            self.assertRegex(key, rf'^{kind.value}/2026/[a-f0-9]{{32}}\.pdf$')
            client().put_object.assert_called_with('document', key, file, file.size, content_type='application/pdf')
            self.assertEqual(Document(object_key=key).url, f'https://files.example.org/document/{key}')
        key = storage.upload_protocol(file, year=2025)
        self.assertRegex(key, r'^protocol/2025/[a-f0-9]{32}\.pdf$')
        self.assertEqual(Tournament(pdf_object_key=key).pdf_url, f'https://files.example.org/document/{key}')

    @patch('apps.core.storage._client')
    def test_photos_and_cover(self, client):
        crop = SimpleUploadedFile('crop.webp', b'RIFF1234WEBP')
        original, cropped = storage.upload_photo(jpeg(), crop, year=2024)
        self.assertRegex(original, r'^2024/[a-f0-9]{32}\.jpg$')
        self.assertEqual(cropped, original.removesuffix('.jpg') + '-crop.webp')
        photo = Photo(object_key=original, cropped_object_key=cropped)
        self.assertEqual(photo.url, f'https://files.example.org/photos/{original}')
        self.assertEqual(photo.cropped_url, f'https://files.example.org/photos/{cropped}')
        key = storage.upload_cover(jpeg())
        self.assertRegex(key, r'^[a-f0-9]{32}\.jpg$')
        self.assertEqual(CoverTemplate(object_key=key).url, f'https://files.example.org/covers/{key}')
        self.assertEqual([call.args[0] for call in client().put_object.call_args_list], ['photos', 'photos', 'covers'])

    @patch('apps.core.storage._client')
    def test_bad_files_and_paths_are_rejected_before_upload(self, client):
        with self.assertRaises(ValidationError):
            storage.upload_document(SimpleUploadedFile('a.pdf', b'bad'), document_type='news', year=2026)
        with self.assertRaises(ValidationError):
            storage.upload_document(SimpleUploadedFile('a.pdf', b'%PDF-1.7'), document_type='../news', year=2026)
        with self.assertRaises(ValidationError):
            storage.upload_photo(jpeg(), jpeg(), year='../2026')
        with self.assertRaises(ValidationError):
            storage.upload_photo(jpeg(), SimpleUploadedFile('a.png', b'<html>'), year=2026)
        client.assert_not_called()

    @patch('apps.core.storage._client')
    def test_failed_crop_upload_removes_original(self, client):
        client().put_object.side_effect = [None, OSError('upload failed')]
        with self.assertRaises(OSError):
            storage.upload_photo(jpeg(), jpeg(), year=2026)
        key = client().put_object.call_args_list[0].args[1]
        client().remove_object.assert_called_once_with('photos', key)

    def test_url_escapes_special_characters_without_credentials(self):
        self.assertEqual(CoverTemplate(object_key='А #1.jpg').url, 'https://files.example.org/covers/%D0%90%20%231.jpg')


class StorageDeletionTests(TestCase):
    @patch('apps.core.storage._client')
    def test_only_committed_deletions_remove_files(self, client):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_user('editor')
        template = CoverTemplate.objects.create(name='Обложка', object_key='cover.jpg', created_by=user, updated_by=user)
        with self.captureOnCommitCallbacks(execute=True):
            with transaction.atomic():
                CoverTemplate.objects.filter(pk=template.pk).delete()
                transaction.set_rollback(True)
        client.assert_not_called()
        with self.captureOnCommitCallbacks(execute=True):
            template.delete()
            client.assert_not_called()
        client().remove_object.assert_called_once_with('covers', 'cover.jpg')
