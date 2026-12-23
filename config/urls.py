from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('panel/', include('apps.panel.urls')),
    path('', include('apps.core.urls')),
]
