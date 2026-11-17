from django.urls import path
from rest_framework.decorators import api_view
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework_simplejwt.views import TokenRefreshView
from . import views


def endpoint(view, methods, request=None):
    wrapped = api_view(methods)(view)
    return extend_schema(methods=methods, request=request, responses={200: OpenApiTypes.ANY, 201: OpenApiTypes.ANY})(wrapped)


urlpatterns = [
    path('auth/login/', endpoint(views.auth_login, ['POST']), name='auth_login'),
    path('auth/register/', endpoint(views.patient_register, ['POST']), name='patient_register'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/me/', endpoint(views.auth_me, ['GET']), name='auth_me'),
    path('auth/logout/', endpoint(views.auth_logout, ['POST']), name='auth_logout'),
    path('auth/users/', endpoint(views.list_users, ['GET']), name='list_users'),
    path('doctors/', endpoint(views.list_doctors, ['GET']), name='list_doctors'),
]
