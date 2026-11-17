from django.urls import path
from rest_framework.decorators import api_view
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from . import views


def endpoint(view, methods, request=None):
    wrapped = api_view(methods)(view)
    return extend_schema(methods=methods, request=request, responses={200: OpenApiTypes.ANY, 201: OpenApiTypes.ANY})(wrapped)


urlpatterns = [
    path('pharmacy/dashboard/', endpoint(views.pharmacy_dashboard, ['GET']), name='pharmacy_dashboard'),
    path('medicines/', endpoint(views.medicines_list_create, ['GET', 'POST']), name='medicines_list_create'),
    path('medicines/<int:med_id>/', endpoint(views.medicine_detail, ['GET', 'PUT', 'PATCH', 'DELETE']), name='medicine_detail'),
    path('medicines/<int:med_id>/stock/', endpoint(views.medicine_stock_update, ['POST']), name='medicine_stock_update'),
    path('pharmacy/prescriptions/', endpoint(views.pharmacy_prescriptions_list, ['GET']), name='pharmacy_prescriptions_list'),
    path('pharmacy/prescriptions/<int:rx_id>/fulfill/', endpoint(views.pharmacy_fulfill_prescription, ['POST']), name='pharmacy_fulfill_prescription'),
]
