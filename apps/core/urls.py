from django.urls import path
from django.views.generic import TemplateView

from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),
    path('news/', views.news_list, name='news_list'),
    path('news/<int:pk>/', views.article, name='article'),
    path('calendar/', views.calendar, name='calendar'),
    path('documents/', views.documents, name='documents'),
    path('documents/templates/<int:pk>/download/', views.excel_template_download, name='excel_template_download'),
    path('results/', views.results, name='results'),
    path('statistics/', views.statistics, name='statistics'),
    path('athletes/<int:pk>/', views.athlete, name='athlete'),
    path('about/', TemplateView.as_view(template_name='core/about.html'), name='about'),
    path('contacts/', TemplateView.as_view(template_name='core/contacts.html'), name='contacts'),
    path('privacy/', TemplateView.as_view(template_name='core/privacy.html'), name='privacy'),
]
