from django.urls import path
from core import views as v
urlpatterns = [
    path('', v.booking), path('admin-panel/', v.admin_page), path('3d/', v.view3d),
    path('view3d/', v.view3d), path('api/rsvp/', v.rsvp), path('api/party/<int:pid>/', v.party), path('api/party/<int:pid>/accept/', v.accept), path('api/party/<int:pid>/next/', v.next_option),
    path('api/families/', v.families),
    path('api/tables/', v.tables), path('api/constraints/', v.constraints),
    path('api/assignments/', v.assignments), path('api/solve/', v.solve_view),
    path('api/assignments/swap/', v.swap),
]