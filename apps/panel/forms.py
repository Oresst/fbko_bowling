"""Формы панели управления и подготовка вложений для MinIO."""

from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from django import forms
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Max, Q
from django.utils import timezone
from PIL import Image, ImageOps
from python_calamine import CalamineError, CalamineWorkbook, PasswordError, SheetTypeEnum

from apps.core import storage
from apps.core.protocol_import import IMPORT_FORMATS
from apps.core.models import (
    Calendar, CalendarKind, Category, CoverTemplate, Document, DocumentType, Holiday, News, Photo, Protocol, Tournament,
    TournamentType, Year,
)


HolidayFormSet = forms.modelformset_factory(Holiday, fields=('is_active',), extra=0, edit_only=True)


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


def save_document(file, kind, season, audit, cleanup, *, title=None, show_in_documents=False):
    key = storage.upload_document(file, document_type=kind, year=season.year)
    cleanup.callback(storage.remove, settings.MINIO_DOCUMENT_BUCKET, key)
    return Document.objects.create(
        **audit, year=season, title=title or Path(file.name).stem, document_type=kind,
        object_key=key, original_name=file.name, size=file.size, show_in_documents=show_in_documents,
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


class ProtocolCreateForm(forms.Form):
    title = forms.CharField(
        label='Название протокола', max_length=255,
        widget=forms.TextInput(attrs={'placeholder': 'Например, Кубок области 2026 · I этап',
                                      'aria-describedby': 'protocol-title-hint'}),
    )
    tournament_type = forms.TypedChoiceField(
        label='Тип турнира', choices=[(kind, kind.label) for kind in IMPORT_FORMATS],
        initial=TournamentType.SINGLES, coerce=TournamentType,
        error_messages={'invalid_choice': 'Доступны личные и парные соревнования.'},
    )
    file = forms.FileField(
        label='Файл Excel', widget=forms.FileInput(attrs={'accept': '.xlsx,.xls'}),
        error_messages={'required': 'Выберите файл Excel.'},
    )

    def __init__(self, *args, instance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance = instance
        if instance:
            self.initial.update(title=instance.title, tournament_type=instance.tournament_type)
            self.fields['file'].required = False
            if instance.tournament_type not in IMPORT_FORMATS:
                self.fields['tournament_type'].choices = [
                    (instance.tournament_type, instance.get_tournament_type_display()),
                    *self.fields['tournament_type'].choices,
                ]

    def clean_file(self):
        file = self.cleaned_data['file']
        if not file:
            if self.data.get('tournament_type') != self.instance.tournament_type:
                raise forms.ValidationError('При смене типа турнира приложите новый файл Excel.')
            return None
        kind = self.cleaned_data.get('tournament_type')
        if kind not in IMPORT_FORMATS:
            raise forms.ValidationError('Загрузка файла доступна для личных и парных соревнований.')
        extension = Path(file.name).suffix.lower()
        if extension not in ('.xlsx', '.xls'):
            raise forms.ValidationError('Выберите файл Excel в формате XLSX или XLS.')
        if file.size > 10 * 1024 * 1024:
            raise forms.ValidationError('Размер файла Excel не должен превышать 10 МБ.')
        try:
            if extension == '.xlsx':
                with ZipFile(file) as archive:
                    archive.getinfo('xl/workbook.xml')
                    if sum(entry.file_size for entry in archive.infolist()) > 64 * 1024 * 1024:
                        raise forms.ValidationError('Книга слишком велика. Удалите лишние данные и оформление.')
            elif file.read(8) != bytes.fromhex('D0CF11E0A1B11AE1'):
                raise forms.ValidationError('Файл не соответствует формату XLS.')
            file.seek(0)
            with CalamineWorkbook.from_filelike(file) as workbook:
                sheet_names = [sheet.name for sheet in workbook.sheets_metadata
                               if sheet.typ == SheetTypeEnum.WorkSheet]
                if not sheet_names:
                    raise forms.ValidationError('В книге Excel нет рабочих листов.')
                self.results = IMPORT_FORMATS[kind].read(workbook, sheet_names)
        except PasswordError as error:
            raise forms.ValidationError('Снимите пароль с файла Excel и загрузите его заново.') from error
        except (BadZipFile, KeyError, CalamineError, OSError, ValueError) as error:
            raise forms.ValidationError('Не удалось открыть книгу Excel. Проверьте файл и его формат.') from error
        finally:
            file.seek(0)
        return file


class DocumentForm(forms.ModelForm):
    title = forms.CharField(max_length=255, widget=forms.TextInput(attrs={'placeholder': 'Название документа'}))
    document_type = forms.ChoiceField(choices=[('', 'Выберите тип документа'), *DocumentType.choices])
    year = forms.ModelChoiceField(queryset=Year.objects.all(), empty_label='Выберите год')
    file = PDFField()

    class Meta:
        model = Document
        fields = ['title', 'document_type', 'year', 'show_in_documents']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['file'].required = not self.instance.pk
        if not self.instance.pk:
            self.initial['show_in_documents'] = True

    def clean_show_in_documents(self):
        return self.cleaned_data.get('document_type') != DocumentType.NEWS and self.cleaned_data['show_in_documents']

    def save(self, user):
        data = self.cleaned_data
        audit = {'created_by': user, 'updated_by': user}
        with ExitStack() as cleanup:
            with transaction.atomic():
                if self.instance.pk:
                    document = self._update(user, cleanup)
                else:
                    document = save_document(
                        data['file'], data['document_type'], data['year'], audit, cleanup, title=data['title'],
                        show_in_documents=data['show_in_documents'],
                    )
            cleanup.pop_all()
        return document

    def _update(self, user, cleanup):
        document = Document.objects.select_for_update().get(pk=self.instance.pk)
        file = self.cleaned_data['file']
        moved = document.year_id != self.instance.year_id or document.document_type != self.instance.document_type
        document.title = self.instance.title
        document.document_type = self.instance.document_type
        document.show_in_documents = self.instance.show_in_documents
        document.year = self.instance.year
        if file or moved:
            old_key = document.object_key
            location = {'document_type': document.document_type, 'year': document.year.year}
            if file:
                document.object_key = storage.upload_document(file, **location)
                document.original_name, document.size = file.name, file.size
            else:
                document.object_key = storage.copy_document(old_key, **location)
            cleanup.callback(storage.remove, settings.MINIO_DOCUMENT_BUCKET, document.object_key)
            storage.delete_after_commit(settings.MINIO_DOCUMENT_BUCKET, old_key)
        document.updated_by = user
        document.save()
        return document


class CompetitionForm(forms.ModelForm):
    class Meta:
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'Например, Кубок Калужской области'}),
            'venue': forms.TextInput(attrs={'placeholder': 'Город и название клуба'}),
            'starts_on': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'ends_on': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['ends_on'].required = False

    def clean(self):
        data = super().clean()
        start = data.get('starts_on')
        if start and 'ends_on' in data:
            if not data['ends_on']:
                data['ends_on'] = start
            elif data['ends_on'] < start:
                self.add_error('ends_on', 'Дата окончания не может быть раньше даты начала.')
        return data


class TournamentCreateForm(CompetitionForm):
    protocol = forms.ModelChoiceField(
        queryset=Protocol.objects.available().order_by('-created_at', '-pk'),
        required=False, empty_label='Без протокола из Excel',
        error_messages={'invalid_choice': 'Протокол отсутствует или уже привязан к другому турниру.'},
    )
    pdf = PDFField(max_length=255)
    version = forms.CharField(required=False, widget=forms.HiddenInput)
    confirm_protocol = forms.BooleanField(required=False)

    class Meta(CompetitionForm.Meta):
        model = Tournament
        fields = ['title', 'venue', 'starts_on', 'ends_on', 'protocol', 'pdf']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields['protocol']
        field.label_from_instance = self.protocol_label
        if self.instance.pk:
            self.initial['version'] = self.instance.updated_at.isoformat()
            self.fields['pdf'].required = False
            current = getattr(self.instance, 'protocol', None)
            if current:
                self.initial['protocol'] = current.pk
                field.queryset = Protocol.objects.filter(
                    Q(pk=current.pk) | Q(tournament__isnull=True),
                ).order_by('-created_at', '-pk')

    def clean_protocol(self):
        if self.instance.pk and 'protocol' not in self.data:
            return getattr(self.instance, 'protocol', None)
        return self.cleaned_data['protocol']

    def clean(self):
        data = super().clean()
        if self.instance.pk and data.get('version') and data['version'] != self.initial['version']:
            raise forms.ValidationError('Турнир изменился. Обновите страницу и проверьте данные.')
        if (self.instance.is_published and 'protocol' in data
                and data['protocol'] != getattr(self.instance, 'protocol', None)
                and not data.get('confirm_protocol')):
            self.add_error('confirm_protocol', 'Подтвердите изменение протокола опубликованного турнира.')
        return data

    @staticmethod
    def protocol_label(protocol):
        date = timezone.localdate(protocol.created_at)
        return f'{protocol.title or "Протокол"} · {protocol.get_tournament_type_display()} · {date:%d.%m.%Y} · № {protocol.pk}'

    def save(self, user):
        data = self.cleaned_data
        tournament = super().save(commit=False)
        if not tournament.pk:
            tournament.created_by = user
        tournament.updated_by = user
        pdf = data['pdf']
        year = tournament.starts_on.year
        old_key = tournament.pdf_object_key
        with ExitStack() as cleanup:
            if pdf:
                tournament.pdf_object_key = storage.upload_protocol(pdf, year=year)
                tournament.pdf_original_name = pdf.name
                tournament.pdf_size = pdf.size
            elif tournament.year.year != year:
                tournament.pdf_object_key = storage.copy_protocol(old_key, year=year)
            if tournament.pdf_object_key != old_key:
                cleanup.callback(storage.remove, settings.MINIO_DOCUMENT_BUCKET, tournament.pdf_object_key)
            with transaction.atomic():
                tournament.year, _ = Year.objects.get_or_create(
                    year=year, defaults={'created_by': user, 'updated_by': user},
                )
                tournament.save_with_protocol(data['protocol'].pk if data['protocol'] else None)
                if old_key and tournament.pdf_object_key != old_key:
                    storage.delete_after_commit(settings.MINIO_DOCUMENT_BUCKET, old_key)
            cleanup.pop_all()
        return tournament


class CalendarForm(CompetitionForm):
    format_kind = CalendarKind.FBKO
    regulation_file = PDFField(required=False)

    class Meta(CompetitionForm.Meta):
        model = Calendar
        fields = ['title', 'kind', 'tournament_type', 'venue', 'starts_on', 'ends_on', 'regulation']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['kind'].choices = [('', 'Выберите тип турнира'), *CalendarKind.choices]
        tournament_type = self.fields['tournament_type']
        tournament_type.choices = [('', 'Выберите формат'), *TournamentType.choices]
        tournament_type.required = self['kind'].value() == self.format_kind
        if not tournament_type.required:
            tournament_type.disabled = True
            self.initial['tournament_type'] = ''
        regulation = self.fields['regulation']
        regulation.empty_label = 'Без регламента'
        regulation.queryset = regulation.queryset.select_related('year').order_by('-year__year', 'title')
        regulation.label_from_instance = lambda doc: f'{doc.title} · {doc.year}'

    def clean(self):
        data = super().clean()
        if data.get('regulation') and data.get('regulation_file'):
            self.add_error('regulation_file', 'Выберите один регламент из списка или загрузите PDF.')
        return data

    def save(self, user):
        event = super().save(commit=False)
        audit = {'created_by': user, 'updated_by': user}
        if not event.pk:
            event.created_by = user
        event.updated_by = user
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


class NewsForm(forms.Form):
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
    remove_photos = forms.ModelMultipleChoiceField(queryset=Photo.objects.none(), required=False)
    crops = forms.JSONField(required=False, widget=forms.HiddenInput)
    documents = forms.ModelMultipleChoiceField(
        queryset=Document.objects.select_related('year').order_by('-year__year', 'title'),
        required=False, widget=forms.CheckboxSelectMultiple,
    )
    pdfs = MultipleFiles(PDFField())
    action = forms.ChoiceField(choices=[('draft', 'Сохранить черновик'), ('publish', 'Опубликовать')])

    def __init__(self, *args, instance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance = instance
        self.current_cover = None
        if instance:
            self.initial.update(
                title=instance.title, category=instance.category_id, summary=instance.summary,
                content=instance.content, tournament=instance.tournament_id,
                cover_template=instance.cover_template_id,
                documents=list(instance.documents.select_related('year').order_by('-year__year', 'title')),
            )
            if instance.tournament_id:
                self.fields['tournament'].queryset = Tournament.objects.filter(
                    Q(news__isnull=True) | Q(pk=instance.tournament_id),
                ).order_by('-starts_on')
            if not instance.cover_template_id:
                self.current_cover = instance.photos.get(is_cover=True)
            self.fields['remove_photos'].queryset = instance.photos.filter(is_cover=False)
            self.fields['action'].choices = [('save', 'Сохранить изменения'), ('publish', 'Опубликовать')]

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
        if 'cover' in data and 'cover_template' in data:
            if not data['cover'] and not data['cover_template'] and self.instance:
                data['cover_template'] = self.instance.cover_template
            elif bool(data['cover']) == bool(data['cover_template']):
                self.add_error('cover', 'Загрузите свою обложку или выберите одну из библиотеки.')
        return data

    def save(self, user):
        data = self.cleaned_data
        audit = {'created_by': user, 'updated_by': user}
        year = timezone.localdate().year
        # При ошибке загрузки или фиксации БД удаляем только новые объекты этого запроса.
        with ExitStack() as cleanup:
            with transaction.atomic():
                if self.instance:
                    item = News.objects.select_for_update().get(pk=self.instance.pk)
                else:
                    item = News(created_by=user)
                previous_tournament_id = item.tournament_id
                item.updated_by = user
                item.category = data['category']
                item.tournament = data['tournament']
                item.title = data['title']
                item.summary = data['summary'] or None
                item.content = data['content'] or None
                item.cover_template = data['cover_template']
                item.save()
                self._save_photos(item, year, audit, cleanup)
                item.documents.set(data['documents'])
                if data['pdfs']:
                    season, _ = Year.objects.get_or_create(year=year, defaults=audit)
                    for file in data['pdfs']:
                        doc = save_document(file, DocumentType.NEWS, season, audit, cleanup)
                        item.documents.add(doc)
                if data['action'] == 'publish' or (item.is_published and item.tournament_id != previous_tournament_id):
                    item.publish(user)
                else:
                    item.validate_cover()
            cleanup.pop_all()
        return item

    def _save_photos(self, item, year, audit, cleanup):
        data = self.cleaned_data
        last_order = 0
        if self.instance:
            if self.current_cover and (data['cover'] or data['cover_template']):
                item.photos.filter(is_cover=True).delete()
            if data['remove_photos']:
                data['remove_photos'].delete()
            if any(key.startswith('photo-') for key in data['crops']):
                self._recrop(item, audit['updated_by'], cleanup)
            if data['gallery']:
                last_order = item.photos.aggregate(last=Max('sort_order', default=0))['last']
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
                object_key=original_key, cropped_object_key=cropped_key,
                sort_order=last_order + index if index else 0, is_cover=index == 0,
            )

    def _recrop(self, item, user, cleanup):
        # Ключи MinIO берём только у оставшихся фотографий этой новости.
        for photo in item.photos.all():
            rect = self.cleaned_data['crops'].get(f'photo-{photo.pk}')
            if rect is None:
                continue
            original = BytesIO(storage.read_photo(photo.object_key))
            cropped, dimensions = crop_image(original, *rect)
            old_key = photo.cropped_object_key
            photo.cropped_object_key = storage.upload_crop(cropped, year=timezone.localdate(photo.created_at).year)
            cleanup.callback(storage.remove, settings.MINIO_PHOTO_BUCKET, photo.cropped_object_key)
            for name, value in dimensions.items():
                setattr(photo, name, value)
            photo.updated_by = user
            photo.save()
            storage.delete_after_commit(settings.MINIO_PHOTO_BUCKET, old_key)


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
