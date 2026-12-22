from django.urls import path
from django.views.generic import TemplateView

from . import content, views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),
    path('news/', views.archive, name='archive'),
    path('news/<slug:slug>/', views.detail, {'kind': 'news'}, name='article'),
    path('calendar/', views.calendar, name='calendar'),
    path('calendar/<slug:slug>/', views.detail, {'kind': 'event'}, name='event'),
    path('documents/', TemplateView.as_view(
        template_name='core/documents.html', extra_context={'documents': content.DOCUMENTS},
    ), name='documents'),
    path('about/', TemplateView.as_view(template_name='core/about.html'), name='about'),
    path('contacts/', TemplateView.as_view(template_name='core/contacts.html'), name='contacts'),
    path('privacy/', TemplateView.as_view(template_name='core/privacy.html'), name='privacy'),
]
