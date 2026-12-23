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
    *[path(f'{key}/', views.section, {'key': key}, name=key) for key in views.SECTIONS],
]
