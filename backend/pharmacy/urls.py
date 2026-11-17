from django.urls import path
from rest_framework.decorators import api_view
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from . import views


def endpoint(view, methods, request=None):
    wrapped = api_view(methods)(view)
    return extend_schema(methods=methods, request=request, responses={200: OpenApiTypes.ANY, 201: OpenApiTypes.ANY})(wrapped)


urlpatterns = [
    # Dashboard
    path('pharmacy/dashboard/', endpoint(views.pharmacy_dashboard, ['GET']), name='pharmacy_dashboard'),
    path('pharmacy/pos-inventory/', endpoint(views.pharmacy_pos_inventory, ['GET']), name='pharmacy_pos_inventory'),
    path('pharmacy/customers/', endpoint(views.pharmacy_customers, ['GET']), name='pharmacy_customers'),
    path('pharmacy/commerce/', endpoint(views.pharmacy_commerce, ['GET']), name='pharmacy_commerce'),
    path('pharmacy/import-template/', endpoint(views.import_template, ['GET']), name='pharmacy_import_template'),
    path('pharmacy/import-stock/', endpoint(views.import_stock, ['POST']), name='pharmacy_import_stock'),
    path('pharmacy/checkout/', endpoint(views.pharmacy_checkout, ['POST']), name='pharmacy_checkout'),
    # Compatibility routes used by the sales and stock-import screens.
    path('pharmacy/sales/', endpoint(views.pharmacy_sales, ['GET', 'POST']), name='pharmacy_sales'),
    path('pharmacy/import/', endpoint(views.pharmacy_bulk_import, ['POST']), name='pharmacy_bulk_import'),
    path('pharmacy/purchases/', endpoint(views.pharmacy_purchases, ['GET', 'POST']), name='pharmacy_purchases'),

    # Medicine CRUD
    path('medicines/', endpoint(views.medicines_list_create, ['GET', 'POST']), name='medicines_list_create'),
    path('medicines/<int:med_id>/', endpoint(views.medicine_detail, ['GET', 'PUT', 'PATCH', 'DELETE']), name='medicine_detail'),
    path('medicines/<int:med_id>/stock/', endpoint(views.medicine_stock_update, ['POST']), name='medicine_stock_update'),

    # Batch management (FIFO)
    path('pharmacy/batches/', endpoint(views.batches_list_create, ['GET', 'POST']), name='batches_list_create'),
    path('pharmacy/batches/<int:batch_id>/', endpoint(views.batch_detail, ['GET', 'PUT', 'PATCH']), name='batch_detail'),

    # Supplier CRUD
    path('pharmacy/suppliers/', endpoint(views.suppliers_list_create, ['GET', 'POST']), name='suppliers_list_create'),
    path('pharmacy/suppliers/<int:supplier_id>/', endpoint(views.supplier_detail, ['GET', 'PUT', 'PATCH', 'DELETE']), name='supplier_detail'),

    # Prescriptions
    path('pharmacy/prescriptions/', endpoint(views.pharmacy_prescriptions_list, ['GET']), name='pharmacy_prescriptions_list'),
    path('pharmacy/prescriptions/<int:rx_id>/fulfill/', endpoint(views.pharmacy_fulfill_prescription, ['POST']), name='pharmacy_fulfill_prescription'),
    path('pharmacy/prescriptions/<int:rx_id>/items/<int:item_id>/deliver/', endpoint(views.pharmacy_deliver_prescription_item, ['POST']), name='pharmacy_deliver_prescription_item'),

    # Inventory Alerts
    path('pharmacy/alerts/', endpoint(views.inventory_alerts_list, ['GET']), name='inventory_alerts_list'),
    path('pharmacy/alerts/<int:alert_id>/resolve/', endpoint(views.inventory_alert_resolve, ['POST']), name='inventory_alert_resolve'),
    path('pharmacy/scan/', endpoint(views.run_inventory_scan, ['POST']), name='run_inventory_scan'),

    # Stock movement log
    path('pharmacy/transactions/', endpoint(views.stock_transactions_list, ['GET']), name='stock_transactions_list'),

    # Reorder rules
    path('pharmacy/reorder-rules/', endpoint(views.reorder_rules_list_create, ['GET', 'POST']), name='reorder_rules'),
]
