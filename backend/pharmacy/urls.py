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
    path('pharmacy/sales/', endpoint(views.pharmacy_sales, ['GET', 'POST']), name='pharmacy_sales'),
    path('pharmacy/purchases/', endpoint(views.pharmacy_purchases, ['GET', 'POST']), name='pharmacy_purchases'),
    path('pharmacy/import/', endpoint(views.pharmacy_bulk_import, ['POST']), name='pharmacy_bulk_import'),
    path('medicines/', endpoint(views.medicines_list_create, ['GET', 'POST']), name='medicines_list_create'),
    path('medicines/<int:med_id>/', endpoint(views.medicine_detail, ['GET', 'PUT', 'PATCH', 'DELETE']), name='medicine_detail'),
    path('medicines/<int:med_id>/stock/', endpoint(views.medicine_stock_update, ['POST']), name='medicine_stock_update'),
    path('pharmacy/prescriptions/', endpoint(views.pharmacy_prescriptions_list, ['GET']), name='pharmacy_prescriptions_list'),
    path('pharmacy/prescriptions/<int:rx_id>/fulfill/', endpoint(views.pharmacy_fulfill_prescription, ['POST']), name='pharmacy_fulfill_prescription'),
    path('pharmacy/prescriptions/<int:rx_id>/items/<int:item_id>/deliver/', endpoint(views.pharmacy_dispense_prescription_item, ['POST']), name='pharmacy_dispense_prescription_item'),
]
