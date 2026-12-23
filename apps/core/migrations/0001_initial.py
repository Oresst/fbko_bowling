import django.db.models.deletion
import django.db.models.expressions
import django.db.models.functions.text
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Category',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('name', models.CharField(max_length=100, unique=True, verbose_name='Название')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор')),
                ('updated_by', models.ForeignKey(db_column='updated_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Последний редактор')),
            ],
            options={
                'verbose_name': 'рубрика',
                'verbose_name_plural': 'рубрики',
                'db_table': 'categories',
            },
        ),
        migrations.CreateModel(
            name='CoverTemplate',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('name', models.CharField(max_length=100, verbose_name='Название')),
                ('object_key', models.CharField(max_length=1024, unique=True, verbose_name='Ключ MinIO')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор')),
                ('updated_by', models.ForeignKey(db_column='updated_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Последний редактор')),
            ],
            options={
                'verbose_name': 'готовая обложка',
                'verbose_name_plural': 'готовые обложки',
                'db_table': 'cover_templates',
            },
        ),
        migrations.CreateModel(
            name='Document',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('title', models.CharField(max_length=255, verbose_name='Название')),
                ('document_type', models.CharField(choices=[('federation', 'Документ федерации'), ('regulation', 'Регламент'), ('news', 'Для новостей')], max_length=30, verbose_name='Тип документа')),
                ('object_key', models.CharField(max_length=1024, unique=True, verbose_name='Ключ MinIO')),
                ('original_name', models.CharField(max_length=255, verbose_name='Имя файла')),
                ('size', models.PositiveBigIntegerField(verbose_name='Размер, байт')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор')),
                ('updated_by', models.ForeignKey(db_column='updated_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Последний редактор')),
            ],
            options={
                'verbose_name': 'документ',
                'verbose_name_plural': 'документы',
                'db_table': 'documents',
            },
        ),
        migrations.CreateModel(
            name='News',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('is_published', models.BooleanField(default=False, verbose_name='Опубликовано')),
                ('published_at', models.DateTimeField(blank=True, null=True, verbose_name='Дата публикации')),
                ('title', models.CharField(max_length=255, verbose_name='Заголовок')),
                ('summary', models.CharField(blank=True, max_length=500, null=True, verbose_name='Краткое описание')),
                ('content', models.TextField(blank=True, null=True, verbose_name='Текст в Markdown')),
                ('category', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='news', to='core.category', verbose_name='Рубрика')),
                ('cover_template', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='news', to='core.covertemplate', verbose_name='Готовая обложка')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор')),
                ('updated_by', models.ForeignKey(db_column='updated_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Последний редактор')),
            ],
            options={
                'verbose_name': 'новость',
                'verbose_name_plural': 'новости',
                'db_table': 'news',
                'abstract': False,
            },
        ),
        migrations.CreateModel(
            name='NewsDocument',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('document', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='core.document', verbose_name='Документ')),
                ('news', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='core.news', verbose_name='Новость')),
            ],
            options={
                'verbose_name': 'вложение новости',
                'verbose_name_plural': 'вложения новостей',
                'db_table': 'news_documents',
            },
        ),
        migrations.AddField(
            model_name='news',
            name='documents',
            field=models.ManyToManyField(blank=True, related_name='news', through='core.NewsDocument', to='core.document', verbose_name='Документы'),
        ),
        migrations.CreateModel(
            name='Photo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('object_key', models.CharField(max_length=1024, unique=True, verbose_name='Ключ оригинала')),
                ('cropped_object_key', models.CharField(max_length=1024, unique=True, verbose_name='Ключ обрезанной версии')),
                ('original_name', models.CharField(max_length=255, verbose_name='Имя файла')),
                ('size', models.PositiveBigIntegerField(verbose_name='Размер, байт')),
                ('width', models.PositiveIntegerField(verbose_name='Ширина')),
                ('height', models.PositiveIntegerField(verbose_name='Высота')),
                ('crop_x', models.PositiveIntegerField(verbose_name='Левая граница')),
                ('crop_y', models.PositiveIntegerField(verbose_name='Верхняя граница')),
                ('crop_width', models.PositiveIntegerField(verbose_name='Ширина области')),
                ('crop_height', models.PositiveIntegerField(verbose_name='Высота области')),
                ('sort_order', models.PositiveIntegerField(default=0, verbose_name='Порядок')),
                ('is_cover', models.BooleanField(default=False, verbose_name='Обложка')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор')),
                ('news', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='photos', to='core.news', verbose_name='Новость')),
                ('updated_by', models.ForeignKey(db_column='updated_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Последний редактор')),
            ],
            options={
                'verbose_name': 'фотография',
                'verbose_name_plural': 'фотографии',
                'db_table': 'photos',
                'ordering': ['sort_order', 'pk'],
            },
        ),
        migrations.CreateModel(
            name='Protocol',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tournament_type', models.CharField(choices=[('singles', 'Личные'), ('doubles', 'Пары'), ('triples', 'Тройки'), ('fives', 'Пятёрки')], max_length=50, verbose_name='Формат')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Время подтверждения импорта')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор импорта')),
            ],
            options={
                'verbose_name': 'протокол',
                'verbose_name_plural': 'протоколы',
                'db_table': 'protocols',
            },
        ),
        migrations.CreateModel(
            name='Division',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('div', models.CharField(choices=[('men', 'Мужчины'), ('women', 'Женщины')], max_length=20, verbose_name='Зачёт')),
                ('protocol', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='divisions', to='core.protocol', verbose_name='Протокол')),
            ],
            options={
                'verbose_name': 'зачёт',
                'verbose_name_plural': 'зачёты',
                'db_table': 'divisions',
                'ordering': ['div'],
            },
        ),
        migrations.CreateModel(
            name='Sportsman',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('first_name', models.CharField(max_length=100, verbose_name='Имя')),
                ('last_name', models.CharField(max_length=100, verbose_name='Фамилия')),
                ('gender', models.CharField(choices=[('male', 'Мужской'), ('female', 'Женский')], max_length=10, verbose_name='Пол')),
                ('grade', models.PositiveSmallIntegerField(choices=[(0, 'Без разряда'), (1, 'III юношеский'), (2, 'II юношеский'), (3, 'I юношеский'), (4, 'III'), (5, 'II'), (6, 'I'), (7, 'КМС'), (8, 'МС'), (9, 'МСМК')], default=0, verbose_name='Высший разряд')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
            ],
            options={
                'verbose_name': 'спортсмен',
                'verbose_name_plural': 'спортсмены',
                'db_table': 'sportsmen',
                'indexes': [models.Index(django.db.models.functions.text.Lower('first_name'), django.db.models.functions.text.Lower('last_name'), models.F('gender'), name='sportsman_name_gender_ci')],
                'constraints': [models.CheckConstraint(condition=models.Q(('grade__in', [0, 1, 2, 3, 4, 5, 6, 7, 8, 9])), name='sportsman_valid_grade'), models.CheckConstraint(condition=models.Q(('gender__in', ['male', 'female'])), name='sportsman_valid_gender')],
            },
        ),
        migrations.CreateModel(
            name='Member',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('result_no', models.PositiveIntegerField(verbose_name='Номер состава')),
                ('slot', models.PositiveSmallIntegerField(verbose_name='Позиция в составе')),
                ('grade', models.PositiveSmallIntegerField(choices=[(0, 'Без разряда'), (1, 'III юношеский'), (2, 'II юношеский'), (3, 'I юношеский'), (4, 'III'), (5, 'II'), (6, 'I'), (7, 'КМС'), (8, 'МС'), (9, 'МСМК')], default=0, verbose_name='Разряд из протокола')),
                ('division', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='members', to='core.division', verbose_name='Зачёт')),
                ('sportsman', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='memberships', to='core.sportsman', verbose_name='Спортсмен')),
            ],
            options={
                'verbose_name': 'участник',
                'verbose_name_plural': 'участники',
                'db_table': 'members',
            },
        ),
        migrations.CreateModel(
            name='Stage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(choices=[('qualification', 'Квалификация'), ('quarterfinal', '1/4 финала'), ('semifinal', '1/2 финала'), ('final', 'Финал'), ('bronze', 'Матч за третье место')], max_length=30, verbose_name='Этап')),
                ('division', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='stages', to='core.division', verbose_name='Зачёт')),
            ],
            options={
                'verbose_name': 'этап',
                'verbose_name_plural': 'этапы',
                'db_table': 'stages',
            },
        ),
        migrations.CreateModel(
            name='StageResult',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('result_no', models.PositiveIntegerField(verbose_name='Номер состава')),
                ('match_no', models.PositiveIntegerField(blank=True, null=True, verbose_name='Номер матча')),
                ('side', models.PositiveSmallIntegerField(blank=True, null=True, verbose_name='Сторона матча')),
                ('outcome', models.CharField(blank=True, choices=[('won', 'Победа'), ('lost', 'Поражение')], max_length=20, null=True, verbose_name='Исход')),
                ('official_total', models.PositiveIntegerField(verbose_name='Сумма кеглей без ролл-оффа')),
                ('final_place', models.PositiveIntegerField(blank=True, null=True, verbose_name='Итоговое место')),
                ('rolof', models.JSONField(blank=True, null=True, verbose_name='Броски ролл-оффа')),
                ('stage', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='results', to='core.stage', verbose_name='Этап')),
            ],
            options={
                'verbose_name': 'результат этапа',
                'verbose_name_plural': 'результаты этапов',
                'db_table': 'stage_results',
            },
        ),
        migrations.CreateModel(
            name='Game',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('game_no', models.PositiveSmallIntegerField(verbose_name='Номер игры')),
                ('pins', models.PositiveSmallIntegerField(verbose_name='Сбитые кегли')),
                ('member', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='games', to='core.member', verbose_name='Участник')),
                ('stage_result', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='games', to='core.stageresult', verbose_name='Результат этапа')),
            ],
            options={
                'verbose_name': 'игра',
                'verbose_name_plural': 'игры',
                'db_table': 'games',
            },
        ),
        migrations.CreateModel(
            name='TeamRound',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('round_no', models.PositiveSmallIntegerField(verbose_name='Номер тура')),
                ('opponent_no', models.PositiveIntegerField(blank=True, null=True, verbose_name='Номер соперника')),
                ('pins_1', models.PositiveIntegerField(verbose_name='Кегли в первой игре')),
                ('pins_2', models.PositiveIntegerField(verbose_name='Кегли во второй игре')),
                ('points', models.PositiveSmallIntegerField(blank=True, null=True, verbose_name='Турнирные очки')),
                ('is_bye', models.BooleanField(default=False, verbose_name='Тур без соперника')),
                ('stage_result', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='team_rounds', to='core.stageresult', verbose_name='Результат этапа')),
            ],
            options={
                'verbose_name': 'тур пятёрок',
                'verbose_name_plural': 'туры пятёрок',
                'db_table': 'team_rounds',
            },
        ),
        migrations.CreateModel(
            name='Technical',
            fields=[
                ('id', models.BigIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ('ram_total', models.PositiveBigIntegerField(verbose_name='Всего ОЗУ, байт')),
                ('ram_available', models.PositiveBigIntegerField(verbose_name='Доступно ОЗУ, байт')),
                ('disk_total', models.PositiveBigIntegerField(verbose_name='Объём диска, байт')),
                ('disk_free', models.PositiveBigIntegerField(verbose_name='Свободно на диске, байт')),
                ('cpu_usage', models.DecimalField(decimal_places=2, max_digits=5, verbose_name='Загрузка процессора, %')),
                ('cpu_cores', models.PositiveSmallIntegerField(verbose_name='Количество ядер')),
                ('uptime', models.PositiveBigIntegerField(verbose_name='Время работы, с')),
                ('database_size', models.PositiveBigIntegerField(verbose_name='Размер базы данных, байт')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Последнее обновление')),
            ],
            options={
                'verbose_name': 'состояние сервера',
                'verbose_name_plural': 'состояние сервера',
                'db_table': 'technical',
                'constraints': [models.CheckConstraint(condition=models.Q(('id', 1)), name='technical_singleton'), models.CheckConstraint(condition=models.Q(('cpu_cores__gt', 0), ('cpu_usage__range', (0, 100))), name='technical_cpu'), models.CheckConstraint(condition=models.Q(('disk_free__lte', models.F('disk_total')), ('ram_available__lte', models.F('ram_total'))), name='technical_capacity')],
            },
        ),
        migrations.CreateModel(
            name='Tournament',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('is_published', models.BooleanField(default=False, verbose_name='Опубликовано')),
                ('published_at', models.DateTimeField(blank=True, null=True, verbose_name='Дата публикации')),
                ('title', models.CharField(max_length=255, verbose_name='Название турнира')),
                ('starts_on', models.DateField(verbose_name='Дата начала')),
                ('ends_on', models.DateField(verbose_name='Дата окончания')),
                ('venue', models.CharField(max_length=255, verbose_name='Место проведения')),
                ('pdf_object_key', models.CharField(max_length=1024, unique=True, verbose_name='Ключ PDF в MinIO')),
                ('pdf_original_name', models.CharField(max_length=255, verbose_name='Имя PDF')),
                ('pdf_size', models.PositiveBigIntegerField(verbose_name='Размер PDF, байт')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор')),
                ('updated_by', models.ForeignKey(db_column='updated_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Последний редактор')),
            ],
            options={
                'verbose_name': 'турнир',
                'verbose_name_plural': 'турниры',
                'db_table': 'tournaments',
                'abstract': False,
            },
        ),
        migrations.AddField(
            model_name='protocol',
            name='tournament',
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='protocol', to='core.tournament', verbose_name='Турнир'),
        ),
        migrations.AddField(
            model_name='news',
            name='tournament',
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='news', to='core.tournament', verbose_name='Турнир'),
        ),
        migrations.CreateModel(
            name='Year',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('year', models.PositiveSmallIntegerField(unique=True, verbose_name='Год')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор')),
                ('updated_by', models.ForeignKey(db_column='updated_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Последний редактор')),
            ],
            options={
                'verbose_name': 'год',
                'verbose_name_plural': 'годы',
                'db_table': 'years',
                'ordering': ['-year'],
            },
        ),
        migrations.AddField(
            model_name='tournament',
            name='year',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='tournaments', to='core.year', verbose_name='Год'),
        ),
        migrations.AddField(
            model_name='document',
            name='year',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='documents', to='core.year', verbose_name='Год'),
        ),
        migrations.CreateModel(
            name='Calendar',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True, verbose_name='Создано')),
                ('updated_at', models.DateTimeField(auto_now=True, verbose_name='Изменено')),
                ('title', models.CharField(max_length=255, verbose_name='Соревнование')),
                ('tournament_type', models.CharField(choices=[('singles', 'Личные'), ('doubles', 'Пары'), ('triples', 'Тройки'), ('fives', 'Пятёрки')], max_length=50, verbose_name='Формат')),
                ('starts_on', models.DateField(verbose_name='Дата начала')),
                ('ends_on', models.DateField(verbose_name='Дата окончания')),
                ('venue', models.CharField(max_length=255, verbose_name='Место проведения')),
                ('created_by', models.ForeignKey(db_column='created_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Автор')),
                ('updated_by', models.ForeignKey(db_column='updated_by', on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL, verbose_name='Последний редактор')),
                ('regulation', models.ForeignKey(blank=True, limit_choices_to={'document_type': 'regulation'}, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='events', to='core.document', verbose_name='Регламент')),
                ('year', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='events', to='core.year', verbose_name='Год')),
            ],
            options={
                'verbose_name': 'событие календаря',
                'verbose_name_plural': 'календарь',
                'db_table': 'calendar',
            },
        ),
        migrations.AddConstraint(
            model_name='newsdocument',
            constraint=models.UniqueConstraint(fields=('news', 'document'), name='news_document_unique'),
        ),
        migrations.AddConstraint(
            model_name='photo',
            constraint=models.UniqueConstraint(condition=models.Q(('is_cover', True)), fields=('news',), name='photo_one_cover'),
        ),
        migrations.AddConstraint(
            model_name='photo',
            constraint=models.CheckConstraint(condition=models.Q(('crop_height__gt', 0), ('crop_width__gt', 0), ('height__gte', django.db.models.expressions.CombinedExpression(models.F('crop_y'), '+', models.F('crop_height'))), ('width__gte', django.db.models.expressions.CombinedExpression(models.F('crop_x'), '+', models.F('crop_width')))), name='photo_crop_in_bounds'),
        ),
        migrations.AddConstraint(
            model_name='photo',
            constraint=models.CheckConstraint(condition=models.Q(('object_key', models.F('cropped_object_key')), _negated=True), name='photo_distinct_keys'),
        ),
        migrations.AddConstraint(
            model_name='division',
            constraint=models.UniqueConstraint(fields=('protocol', 'div'), name='division_per_protocol'),
        ),
        migrations.AddConstraint(
            model_name='division',
            constraint=models.CheckConstraint(condition=models.Q(('div__in', ['men', 'women'])), name='division_valid_code'),
        ),
        migrations.AddConstraint(
            model_name='member',
            constraint=models.UniqueConstraint(fields=('division', 'result_no', 'slot'), name='member_slot_unique'),
        ),
        migrations.AddConstraint(
            model_name='member',
            constraint=models.UniqueConstraint(fields=('division', 'sportsman'), name='member_per_division'),
        ),
        migrations.AddConstraint(
            model_name='member',
            constraint=models.CheckConstraint(condition=models.Q(('result_no__gt', 0), ('slot__range', (1, 5))), name='member_number_slot'),
        ),
        migrations.AddConstraint(
            model_name='member',
            constraint=models.CheckConstraint(condition=models.Q(('grade__in', [0, 1, 2, 3, 4, 5, 6, 7, 8, 9])), name='member_valid_grade'),
        ),
        migrations.AddConstraint(
            model_name='stage',
            constraint=models.UniqueConstraint(fields=('division', 'code'), name='stage_per_division'),
        ),
        migrations.AddConstraint(
            model_name='stage',
            constraint=models.CheckConstraint(condition=models.Q(('code__in', ['qualification', 'quarterfinal', 'semifinal', 'final', 'bronze'])), name='stage_valid_code'),
        ),
        migrations.AddConstraint(
            model_name='stageresult',
            constraint=models.UniqueConstraint(fields=('stage', 'result_no'), name='stage_result_per_team'),
        ),
        migrations.AddConstraint(
            model_name='stageresult',
            constraint=models.UniqueConstraint(fields=('stage', 'match_no', 'side'), name='stage_result_match_side'),
        ),
        migrations.AddConstraint(
            model_name='stageresult',
            constraint=models.CheckConstraint(condition=models.Q(('result_no__gt', 0), models.Q(('final_place__isnull', True), ('final_place__gt', 0), _connector='OR')), name='stage_result_numbers'),
        ),
        migrations.AddConstraint(
            model_name='stageresult',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('match_no__isnull', True), ('outcome__isnull', True), ('rolof__isnull', True), ('side__isnull', True)), models.Q(('match_no__gt', 0), ('match_no__isnull', False), ('outcome__in', ['won', 'lost']), ('outcome__isnull', False), ('side__in', [1, 2]), ('side__isnull', False)), _connector='OR'), name='stage_result_match_fields'),
        ),
        migrations.AddConstraint(
            model_name='game',
            constraint=models.UniqueConstraint(fields=('stage_result', 'member', 'game_no'), name='game_per_player'),
        ),
        migrations.AddConstraint(
            model_name='game',
            constraint=models.CheckConstraint(condition=models.Q(('game_no__range', (1, 6)), ('pins__lte', 300)), name='game_number_pins'),
        ),
        migrations.AddConstraint(
            model_name='teamround',
            constraint=models.UniqueConstraint(fields=('stage_result', 'round_no'), name='team_round_per_result'),
        ),
        migrations.AddConstraint(
            model_name='teamround',
            constraint=models.CheckConstraint(condition=models.Q(('pins_1__lte', 1500), ('pins_2__lte', 1500), ('points__lte', 6), ('round_no__gt', 0)), name='team_round_scores'),
        ),
        migrations.AddConstraint(
            model_name='teamround',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('is_bye', True), ('opponent_no__isnull', True), ('points', 0), ('points__isnull', False)), models.Q(('is_bye', False), ('opponent_no__gt', 0), ('opponent_no__isnull', False)), _connector='OR'), name='team_round_opponent'),
        ),
        migrations.AddConstraint(
            model_name='protocol',
            constraint=models.CheckConstraint(condition=models.Q(('tournament_type__in', ['singles', 'doubles', 'triples', 'fives'])), name='protocol_valid_type'),
        ),
        migrations.AddConstraint(
            model_name='news',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('is_published', True), ('published_at__isnull', False)), models.Q(('is_published', False), ('published_at__isnull', True)), _connector='OR'), name='news_publication_date'),
        ),
        migrations.AddConstraint(
            model_name='news',
            constraint=models.CheckConstraint(condition=models.Q(('tournament__isnull', False), models.Q(('content__isnull', False), ('content__regex', '\\S')), _connector='OR'), name='news_content_or_tournament'),
        ),
        migrations.AddConstraint(
            model_name='year',
            constraint=models.CheckConstraint(condition=models.Q(('year__gt', 0)), name='year_positive'),
        ),
        migrations.AddConstraint(
            model_name='tournament',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('is_published', True), ('published_at__isnull', False)), models.Q(('is_published', False), ('published_at__isnull', True)), _connector='OR'), name='tournament_publication_date'),
        ),
        migrations.AddConstraint(
            model_name='tournament',
            constraint=models.CheckConstraint(condition=models.Q(('ends_on__gte', models.F('starts_on'))), name='tournament_dates'),
        ),
        migrations.AddConstraint(
            model_name='tournament',
            constraint=models.CheckConstraint(condition=models.Q(('pdf_original_name__iendswith', '.pdf'), ('pdf_size__gt', 0), models.Q(('pdf_object_key', ''), _negated=True)), name='tournament_pdf'),
        ),
        migrations.AddConstraint(
            model_name='document',
            constraint=models.CheckConstraint(condition=models.Q(('document_type__in', ['federation', 'regulation', 'news'])), name='document_valid_type'),
        ),
        migrations.AddConstraint(
            model_name='document',
            constraint=models.CheckConstraint(condition=models.Q(('original_name__iendswith', '.pdf'), ('size__gt', 0)), name='document_pdf'),
        ),
        migrations.AddConstraint(
            model_name='calendar',
            constraint=models.CheckConstraint(condition=models.Q(('ends_on__gte', models.F('starts_on'))), name='calendar_dates'),
        ),
        migrations.AddConstraint(
            model_name='calendar',
            constraint=models.CheckConstraint(condition=models.Q(('tournament_type__in', ['singles', 'doubles', 'triples', 'fives'])), name='calendar_valid_type'),
        ),
    ]
