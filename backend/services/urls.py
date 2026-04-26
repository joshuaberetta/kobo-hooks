from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    WebhookServiceViewSet,
    DeliveryLogListView,
    ProjectSummaryView,
    DashboardView,
)

project_services_router = DefaultRouter()
project_services_router.register(
    r'services', WebhookServiceViewSet, basename='project-service'
)

services_router = DefaultRouter()
services_router.register(r'services', WebhookServiceViewSet, basename='service')

urlpatterns = [
    # Nested under projects
    path('projects/<int:project_id>/', include(project_services_router.urls)),
    path('projects/<int:project_id>/summary/', ProjectSummaryView.as_view(), name='project-summary'),
    # Top-level services
    path('', include(services_router.urls)),
    # Logs
    path('logs/', DeliveryLogListView.as_view(), name='logs'),
    # Dashboard
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
]
