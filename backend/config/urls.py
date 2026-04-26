from django.contrib import admin
from django.urls import path, include
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)
from .views import CurrentUserView

urlpatterns = [
    path('admin/', admin.site.urls),
    # Auth
    path('api/auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/auth/token/verify/', TokenVerifyView.as_view(), name='token_verify'),
    path('api/auth/me/', CurrentUserView.as_view(), name='current_user'),
    # Apps
    path('api/', include('accounts.urls')),
    path('api/', include('projects.urls')),
    path('api/', include('services.urls')),
]
