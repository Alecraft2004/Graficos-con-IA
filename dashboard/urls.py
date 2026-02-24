from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'), # Aquí cargará el HTML visual
    path('api/simulate', views.api_simulate, name='api_simulate'), # El motor de los botones
    path('api/chat', views.api_chat, name='api_chat'), # El chat general de n8n
]