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
    path('years/create/', views.year_create, name='year_create'),
    path('documents/create/', views.document_create, name='document_create'),
    path('calendar/create/', views.calendar_create, name='calendar_create'),
    path('news/create/', views.news_create, name='news_create'),
    path('categories/create/', views.category_create, name='category_create'),
    path('news/preview/', views.news_preview, name='news_preview'),
    path('news/<int:pk>/publication/', views.news_publication, name='news_publication'),
    *[path(f'{key}/', views.section, {'key': key}, name=key) for key in views.SECTIONS],
]
