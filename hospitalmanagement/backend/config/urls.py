from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework_simplejwt.views import TokenRefreshView
from hms.auth import LoginView, LogoutView, MeView

urlpatterns = [
 path('admin/', admin.site.urls),
 path('api/auth/login/', LoginView.as_view(), name='login'),
 path('api/auth/logout/', LogoutView.as_view(), name='logout'),
 path('api/auth/me/', MeView.as_view(), name='me'),
 path('api/auth/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
 path('api/', include('hms.urls')),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
