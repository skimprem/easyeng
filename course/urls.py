from django.urls import path

from . import views

app_name = "course"

urlpatterns = [
    path("", views.home, name="home"),
    path("activity/<int:pk>/check/", views.activity_check, name="check"),
    path("activity/<int:pk>/words/", views.add_words, name="add_words"),
    path("<slug:level>/<int:unit>/", views.unit_detail, name="unit"),
    path("<slug:level>/<int:unit>/<slug:lesson>/", views.lesson_detail, name="lesson"),
]
