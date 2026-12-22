from django.urls import path
from django.views.generic import TemplateView

from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),
    path('news/', views.archive, name='archive'),
    path('news/<slug:slug>/', views.detail, {'kind': 'news'}, name='article'),
    path('calendar/', views.calendar, name='calendar'),
    path('calendar/<slug:slug>/', views.detail, {'kind': 'event'}, name='event'),
    path('documents/', views.documents, name='documents'),
    path('results/', views.results, name='results'),
    path('results/<slug:slug>.csv', views.results_csv, name='results_csv'),
    path('about/', TemplateView.as_view(template_name='core/about.html'), name='about'),
    path('contacts/', TemplateView.as_view(template_name='core/contacts.html'), name='contacts'),
    path('privacy/', TemplateView.as_view(template_name='core/privacy.html'), name='privacy'),
]
