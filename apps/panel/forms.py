"""Формы панели управления и подготовка вложений для MinIO."""

from contextlib import ExitStack
from io import BytesIO
from pathlib import Path

from django import forms
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageOps

from apps.core import storage
from apps.core.models import (
    Calendar, Category, CoverTemplate, Document, DocumentType, News, Photo, Tournament, TournamentType, Year,
)


class MultipleInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFiles(forms.FileField):
    def __init__(self, field, **kwargs):
        self.field = field
        super().__init__(required=False, widget=MultipleInput(attrs=field.widget.attrs), **kwargs)

    def clean(self, data, initial=None):
        return [self.field.clean(file) for file in data or []]


class NewsImage(forms.ImageField):
    widget = forms.FileInput(attrs={'accept': 'image/jpeg,image/png,image/webp'})

    def to_python(self, data):
        file = super().to_python(data)
        if file and file.image.format not in ('JPEG', 'PNG', 'WEBP'):
            raise forms.ValidationError('Загрузите изображение JPEG, PNG или WebP.')
        return file


class PDFField(forms.FileField):
    widget = forms.FileInput(attrs={'accept': 'application/pdf,.pdf'})

    def to_python(self, data):
        file = super().to_python(data)
        if file:
            header = file.read(5)
            file.seek(0)
            if Path(file.name).suffix.lower() != '.pdf' or header != b'%PDF-':
                raise forms.ValidationError('Выберите файл PDF.')
        return file


def save_document(file, kind, season, audit, cleanup, *, title=None):
    key = storage.upload_document(file, document_type=kind, year=season.year)
    cleanup.callback(storage.remove, settings.MINIO_DOCUMENT_BUCKET, key)
    return Document.objects.create(
        **audit, year=season, title=title or Path(file.name).stem, document_type=kind,
        object_key=key, original_name=file.name, size=file.size,
    )


class YearCreateForm(forms.Form):
    year = forms.RegexField(
        regex=r'^[1-9][0-9]{3}$', label='Год сезона',
        widget=forms.TextInput(attrs={
            'inputmode': 'numeric', 'maxlength': 4, 'autofocus': True, 'autocomplete': 'off',
            'aria-describedby': 'year-hint',
        }),
        error_messages={'required': 'Укажите год.', 'invalid': 'Введите год из четырёх цифр.'},
    )

    def clean_year(self):
        return int(self.cleaned_data['year'])

    def save(self, user):
        return Year.objects.get_or_create(
            year=self.cleaned_data['year'], defaults={'created_by': user, 'updated_by': user},
        )


class DocumentCreateForm(forms.Form):
    title = forms.CharField(max_length=255, widget=forms.TextInput(attrs={'placeholder': 'Название документа'}))
    document_type = forms.ChoiceField(choices=[('', 'Выберите тип документа'), *DocumentType.choices])
    year = forms.ModelChoiceField(queryset=Year.objects.all(), empty_label='Выберите год')
    file = PDFField()

    def save(self, user):
        data = self.cleaned_data
        audit = {'created_by': user, 'updated_by': user}
        with ExitStack() as cleanup:
            with transaction.atomic():
                document = save_document(
                    data['file'], data['document_type'], data['year'], audit, cleanup, title=data['title'],
                )
            cleanup.pop_all()
        return document


class CalendarCreateForm(forms.ModelForm):
    regulation_file = PDFField(required=False)

    class Meta:
        model = Calendar
        fields = ['title', 'tournament_type', 'venue', 'starts_on', 'ends_on', 'regulation']
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'Например, Кубок Калужской области'}),
            'venue': forms.TextInput(attrs={'placeholder': 'Город и название клуба'}),
            'starts_on': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'ends_on': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['ends_on'].required = False
        self.fields['tournament_type'].choices = [('', 'Выберите формат'), *TournamentType.choices]
        regulation = self.fields['regulation']
        regulation.empty_label = 'Без регламента'
        regulation.queryset = regulation.queryset.select_related('year').order_by('-year__year', 'title')
        regulation.label_from_instance = lambda doc: f'{doc.title} · {doc.year}'

    def clean(self):
        data = super().clean()
        start = data.get('starts_on')
        if start and 'ends_on' in data:
            if not data['ends_on']:
                data['ends_on'] = start
            elif data['ends_on'] < start:
                self.add_error('ends_on', 'Дата окончания не может быть раньше даты начала.')
        if data.get('regulation') and data.get('regulation_file'):
            self.add_error('regulation_file', 'Выберите один регламент из списка или загрузите PDF.')
        return data

    def save(self, user):
        event = super().save(commit=False)
        audit = {'created_by': user, 'updated_by': user}
        event.created_by = event.updated_by = user
        with ExitStack() as cleanup:
            with transaction.atomic():
                event.year, _ = Year.objects.get_or_create(year=event.starts_on.year, defaults=audit)
                file = self.cleaned_data['regulation_file']
                if file:
                    event.regulation = save_document(file, DocumentType.REGULATION, event.year, audit, cleanup)
                event.save()
            cleanup.pop_all()
        return event


class CategoryCreateForm(forms.Form):
    name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={
        'placeholder': 'Например, Объявления', 'autocomplete': 'off', 'autofocus': True,
    }))

    def save(self, user):
        name = ' '.join(self.cleaned_data['name'].split())
        return Category.objects.get_or_create(
            name__iexact=name, defaults={'name': name, 'created_by': user, 'updated_by': user},
        )


class NewsCreateForm(forms.Form):
    title = forms.CharField(max_length=255, widget=forms.TextInput(attrs={'placeholder': 'Заголовок новости'}))
    category = forms.ModelChoiceField(queryset=Category.objects.order_by('name'), empty_label='Выберите рубрику')
    tournament = forms.ModelChoiceField(
        queryset=Tournament.objects.filter(news__isnull=True).order_by('-starts_on'),
        required=False, empty_label='Без турнира',
    )
    summary = forms.CharField(max_length=500, required=False, widget=forms.Textarea(attrs={
        'rows': 3, 'placeholder': 'Короткий текст для карточки новости',
    }))
    content = forms.CharField(required=False, widget=forms.Textarea(attrs={
        'rows': 10, 'placeholder': 'Напишите текст новости…',
    }))
    cover_template = forms.ModelChoiceField(queryset=CoverTemplate.objects.order_by('name'), required=False)
    cover = NewsImage(required=False)
    gallery = MultipleFiles(NewsImage())
    crops = forms.JSONField(required=False, widget=forms.HiddenInput)
    documents = forms.ModelMultipleChoiceField(
        queryset=Document.objects.select_related('year').order_by('-year__year', 'title'),
        required=False, widget=forms.CheckboxSelectMultiple,
    )
    pdfs = MultipleFiles(PDFField())
    action = forms.ChoiceField(choices=[('draft', 'Сохранить черновик'), ('publish', 'Опубликовать')])

    def clean_crops(self):
        crops = self.cleaned_data.get('crops')
        if crops is None:
            return {}
        if isinstance(crops, dict) and all(
            isinstance(rect, list) and len(rect) == 3 and
            all(type(value) in (float, int) for value in rect) and
            0 <= rect[0] <= 1 and 0 <= rect[1] <= 1 and 1 <= rect[2] <= 4
            for rect in crops.values()
        ):
            return crops
        raise forms.ValidationError('Проверьте область кадрирования.')

    def clean(self):
        data = super().clean()
        if 'tournament' in data and not data['tournament'] and not data.get('content'):
            self.add_error('content', 'Для обычной новости заполните полное описание.')
        if 'cover' in data and 'cover_template' in data and bool(data['cover']) == bool(data['cover_template']):
            self.add_error('cover', 'Загрузите свою обложку или выберите одну из библиотеки.')
        return data

    def save(self, user):
        data = self.cleaned_data
        audit = {'created_by': user, 'updated_by': user}
        year = timezone.localdate().year
        # При ошибке загрузки или фиксации БД удаляем только новые объекты этого запроса.
        with ExitStack() as cleanup:
            with transaction.atomic():
                item = News.objects.create(
                    **audit, category=data['category'], tournament=data['tournament'], title=data['title'],
                    summary=data['summary'] or None, content=data['content'] or None,
                    cover_template=data['cover_template'],
                )
                for index, file in enumerate([data['cover'], *data['gallery']]):
                    if not file:
                        continue
                    crop = data['crops'].get(str(index), (.5, .5, 1))
                    cropped, dimensions = crop_image(file, *crop)
                    original_key, cropped_key = storage.upload_photo(file, cropped, year=year)
                    for key in (original_key, cropped_key):
                        cleanup.callback(storage.remove, settings.MINIO_PHOTO_BUCKET, key)
                    Photo.objects.create(
                        **audit, news=item, original_name=file.name, size=file.size, **dimensions,
                        object_key=original_key, cropped_object_key=cropped_key, sort_order=index, is_cover=index == 0,
                    )
                item.documents.set(data['documents'])
                if data['pdfs']:
                    season, _ = Year.objects.get_or_create(year=year, defaults=audit)
                    for file in data['pdfs']:
                        doc = save_document(file, DocumentType.NEWS, season, audit, cleanup)
                        item.documents.add(doc)
                if data['action'] == 'publish':
                    item.publish(user)
                else:
                    item.validate_cover()
            cleanup.pop_all()
        return item


def crop_image(file, x, y, zoom):
    """Положение задано долей доступного смещения в окне карточки 754 × 386."""
    file.seek(0)
    with Image.open(file) as source:
        image = ImageOps.exif_transpose(source)
    width, height = image.size
    scale = min(width / 754, height / 386) / zoom
    w, h = max(1, round(754 * scale)), max(1, round(386 * scale))
    left, top = round((width - w) * x), round((height - h) * y)
    crop = image.crop((left, top, left + w, top + h))
    crop.thumbnail((1508, 772), Image.Resampling.LANCZOS)
    output = BytesIO()
    crop.save(output, 'WEBP', quality=88)
    return ContentFile(output.getvalue(), name='crop.webp'), {
        'width': width, 'height': height, 'crop_x': left, 'crop_y': top, 'crop_width': w, 'crop_height': h,
    }
