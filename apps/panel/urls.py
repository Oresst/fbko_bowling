from django.contrib.auth.views import LogoutView
from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = 'panel'

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='panel:news'), name='index'),
    path('login/', views.PanelLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(next_page='panel:login'), name='logout'),
    path('backups/', views.backups, name='backups'),
    path('backups/create/', views.backup_create, name='backup_create'),
    path('backups/<str:filename>/download/', views.backup_download, name='backup_download'),
    path('holidays/', views.holidays, name='holidays'),
    path('years/create/', views.year_create, name='year_create'),
    path('documents/create/', views.document_editor, name='document_create'),
    path('documents/library/', views.document_library, name='document_library'),
    path('documents/<int:pk>/edit/', views.document_editor, name='document_edit'),
    path('documents/<int:pk>/delete/', views.document_delete, name='document_delete'),
    path('calendar/create/', views.calendar_editor, name='calendar_create'),
    path('calendar/<int:pk>/edit/', views.calendar_editor, name='calendar_edit'),
    path('calendar/<int:pk>/delete/', views.calendar_delete, name='calendar_delete'),
    path('protocols/create/', views.protocol_editor, name='protocol_create'),
    path('protocols/<int:pk>/edit/', views.protocol_editor, name='protocol_edit'),
    path('protocols/confirm/', views.protocol_confirm, name='protocol_confirm'),
    path('protocols/<int:pk>/', views.protocol_detail, name='protocol_detail'),
    path('protocols/<int:pk>/delete/', views.protocol_delete, name='protocol_delete'),
    path('protocols/<int:pk>/pdf/', views.protocol_pdf, name='protocol_pdf'),
    path('results/create/', views.tournament_editor, name='tournament_create'),
    path('results/<int:pk>/edit/', views.tournament_editor, name='tournament_edit'),
    path('results/<int:pk>/publication/', views.tournament_publication, name='tournament_publication'),
    path('news/create/', views.news_editor, name='news_create'),
    path('news/<int:pk>/edit/', views.news_editor, name='news_edit'),
    path('news/<int:pk>/delete/', views.news_delete, name='news_delete'),
    path('categories/create/', views.category_create, name='category_create'),
    path('news/preview/', views.news_preview, name='news_preview'),
    path('news/<int:pk>/publication/', views.news_publication, name='news_publication'),
    path('news/<int:pk>/pin/', views.news_pin, name='news_pin'),
    *[path(f'{key}/', views.section, {'key': key}, name=key) for key in views.SECTIONS],
]
