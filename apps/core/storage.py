"""Публичные файлы сайта. В моделях сохраняются только ключи внутри бакетов."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.files import File
from django.db import transaction


@lru_cache(maxsize=1)
def _client():
    from minio import Minio

    if not settings.MINIO_ACCESS_KEY or not settings.MINIO_SECRET_KEY:
        raise ImproperlyConfigured('Задайте MINIO_ACCESS_KEY и MINIO_SECRET_KEY для загрузки файлов.')
    return Minio(
        settings.MINIO_ENDPOINT, access_key=settings.MINIO_ACCESS_KEY, secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE, region='us-east-1',
    )


def public_url(bucket, key):
    return f'{settings.MINIO_PUBLIC_URL}/{bucket}/{quote(key, safe="/")}'


def _year(year):
    if type(year) is not int or not 1 <= year <= 9999:
        raise ValidationError('Для размещения файла укажите год числом.')
    return str(year)


def _header(file):
    file.seek(0)
    header = file.read(12)
    file.seek(0)
    return header


def _put(bucket, key, file, content_type):
    file.seek(0)
    _client().put_object(bucket, key, file, file.size, content_type=content_type)
    return key


def _pdf_key(folder, year):
    return f'{folder}/{_year(year)}/{uuid4().hex}.pdf'


def _pdf(file, folder, year):
    if Path(file.name).suffix.lower() != '.pdf' or not _header(file).startswith(b'%PDF-'):
        raise ValidationError('Ожидается файл PDF.')
    key = _pdf_key(folder, year)
    return _put(settings.MINIO_DOCUMENT_BUCKET, key, file, 'application/pdf')


def _document_folder(document_type):
    from .models import DocumentType

    if document_type not in DocumentType.values:
        raise ValidationError('Неизвестный тип документа.')
    return document_type


def upload_document(file, *, document_type, year):
    return _pdf(file, _document_folder(document_type), year)


def _copy_pdf(old_key, folder, year):
    from minio.commonconfig import CopySource

    bucket = settings.MINIO_DOCUMENT_BUCKET
    key = _pdf_key(folder, year)
    _client().copy_object(bucket, key, CopySource(bucket, old_key))
    return key


def copy_document(old_key, *, document_type, year):
    return _copy_pdf(old_key, _document_folder(document_type), year)


def copy_protocol(old_key, *, year):
    return _copy_pdf(old_key, 'protocol', year)


def upload_protocol(file, *, year):
    return _pdf(file, 'protocol', year)


def _image_format(file):
    header = _header(file)
    if header.startswith(b'\xff\xd8\xff'):
        return 'jpg', 'image/jpeg'
    if header.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png', 'image/png'
    if header.startswith(b'RIFF') and header[8:] == b'WEBP':
        return 'webp', 'image/webp'
    raise ValidationError('Ожидается изображение JPEG, PNG или WebP.')


def upload_cover(file):
    extension, mime = _image_format(file)
    return _put(settings.MINIO_COVER_BUCKET, f'{uuid4().hex}.{extension}', file, mime)


def upload_builtin_cover(slug):
    """Только штатные SVG из репозитория. Пользовательские файлы проверяет upload_cover."""
    source = settings.BASE_DIR / 'static' / 'images' / f'{slug}.svg'
    with source.open('rb') as file:
        return _put(settings.MINIO_COVER_BUCKET, f'fbko-{slug}.svg', File(file), 'image/svg+xml')


def upload_photo(original, cropped, *, year):
    """Обе версии передаются уже подготовленными. Возвращаем ключи в порядке полей Photo."""
    prefix = f'{_year(year)}/{uuid4().hex}'
    extension, mime = _image_format(original)
    crop_extension, crop_mime = _image_format(cropped)
    bucket = settings.MINIO_PHOTO_BUCKET
    key = _put(bucket, f'{prefix}.{extension}', original, mime)
    try:
        crop_key = _put(bucket, f'{prefix}-crop.{crop_extension}', cropped, crop_mime)
    except Exception:
        _client().remove_object(bucket, key)
        raise
    return key, crop_key


def read_photo(key):
    response = _client().get_object(settings.MINIO_PHOTO_BUCKET, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def upload_crop(cropped, *, year):
    extension, mime = _image_format(cropped)
    key = f'{_year(year)}/{uuid4().hex}-crop.{extension}'
    return _put(settings.MINIO_PHOTO_BUCKET, key, cropped, mime)


def delete_after_commit(bucket, *keys):
    """При отмене транзакции файлы старой записи должны остаться в хранилище."""
    for key in keys:
        # Ошибка очистки не должна запускать откат загрузок уже сохранённой записи.
        transaction.on_commit(lambda key=key: remove(bucket, key), robust=True)


def remove(bucket, key):
    _client().remove_object(bucket, key)
