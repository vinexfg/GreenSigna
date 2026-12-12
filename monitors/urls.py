from django.urls import path

from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('configuracoes/', views.settings_view, name='settings'),
    path('monitores/novo/', views.monitor_create, name='monitor_create'),
    path('monitores/<int:pk>/', views.monitor_detail, name='monitor_detail'),
    path('monitores/<int:pk>/editar/', views.monitor_edit, name='monitor_edit'),
    path('monitores/<int:pk>/historico.csv', views.monitor_checks_csv, name='monitor_checks_csv'),
    path('monitores/<int:pk>/pausar/', views.monitor_pause, name='monitor_pause'),
    path('monitores/<int:pk>/retomar/', views.monitor_resume, name='monitor_resume'),
    path('monitores/<int:pk>/verificar/', views.monitor_check_now, name='monitor_check_now'),
    path('monitores/<int:pk>/verificar/status/', views.monitor_check_status, name='monitor_check_status'),
    path('monitores/<int:pk>/excluir/', views.monitor_delete, name='monitor_delete'),
]
