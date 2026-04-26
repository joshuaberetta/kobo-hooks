from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import AvailableProjectsView, MonitoredProjectViewSet

# Nested under connections
connection_projects_router = DefaultRouter()
connection_projects_router.register(
    r'projects', MonitoredProjectViewSet, basename='connection-project'
)

# Top-level projects (for PATCH/DELETE by project id)
projects_router = DefaultRouter()
projects_router.register(r'projects', MonitoredProjectViewSet, basename='project')

urlpatterns = [
    path(
        'connections/<int:connection_id>/available-projects/',
        AvailableProjectsView.as_view(),
        name='available-projects',
    ),
    path(
        'connections/<int:connection_id>/',
        include(connection_projects_router.urls),
    ),
    path('', include(projects_router.urls)),
]
