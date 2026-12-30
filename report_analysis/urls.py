from django.urls import path
from . import views

app_name = 'report_analysis'

urlpatterns = [
    path('', views.report_dashboard, name='dashboard'),
    path('<int:report_id>/', views.report_detail, name='detail'),
    path('<int:report_id>/delete/', views.delete_report, name='delete'),
]
