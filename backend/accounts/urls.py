from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import KoboConnectionViewSet

router = DefaultRouter()
router.register(r'connections', KoboConnectionViewSet, basename='connection')

urlpatterns = [
    path('', include(router.urls)),
]
