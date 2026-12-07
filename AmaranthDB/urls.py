from __future__ import annotations

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views
from genome import views as genome_views


urlpatterns = [
    # Old sections from the template project (articles, gene catalogue, hosts, metagenomes, symbionts,
    # amplicons, feedback, resources) were removed from the site on 2026-12-03; see backups/demo_cleanup_20261203/.
    # JBrowse requires HTTP byte ranges for tabix, BigWig, and indexed VCF tracks.
    path("static/popamaranth/data/<path:relative_path>", genome_views.popamaranth_data, name="popamaranth_static_data"),
    path("admin/", admin.site.urls),
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("help/", views.help_page, name="help"),
    path("contribute/", views.contribute, name="contribute"),
    path("news/", views.news_list, name="news_list"),
    path("news/<slug:slug>/", views.news_detail, name="news_detail"),
    path("genome/", include("genome.urls")),
    path("accounts/login/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("accounts/password_reset/", auth_views.PasswordResetView.as_view(template_name="registration/password_reset.html"), name="password_reset"),
    path("accounts/password_reset/done/", auth_views.PasswordResetDoneView.as_view(template_name="registration/password_reset_done.html"), name="password_reset_done"),
    path("accounts/reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(template_name="registration/password_reset_confirm.html"), name="password_reset_confirm"),
    path("accounts/reset/done/", auth_views.PasswordResetCompleteView.as_view(template_name="registration/password_reset_complete.html"), name="password_reset_complete"),
    path("accounts/signup/", views.signup_page, name="signup"),
    path("accounts/profile/", views.user_profile, name="user_profile"),
    path("ajax/login/", views.ajax_login, name="ajax_login"),
    path("ajax/signup/", views.ajax_signup, name="ajax_signup"),
    path("cart/", views.cart_view, name="cart_view"),
    path("cart/add/", views.cart_add, name="cart_add"),
    path("cart/remove/", views.cart_remove, name="cart_remove"),
    path("cart/clear/", views.cart_clear, name="cart_clear"),
    path("cart/checkout/", views.cart_checkout, name="cart_checkout"),
    path("dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("dashboard/species/add/", views.admin_not_implemented, name="admin_add_species"),
    path("dashboard/species/<int:pk>/delete/", views.admin_not_implemented, name="admin_delete_species"),
    path("dashboard/assembly/add/", views.admin_not_implemented, name="admin_add_assembly"),
    path("dashboard/assembly/<int:pk>/delete/", views.admin_not_implemented, name="admin_delete_assembly"),
    path("dashboard/gene/add/", views.admin_not_implemented, name="admin_add_gene"),
    path("dashboard/gene/<str:pk>/delete/", views.admin_not_implemented, name="admin_delete_gene"),
]

if settings.DEBUG and "django_browser_reload" in settings.INSTALLED_APPS:
    urlpatterns.append(path("__reload__/", include("django_browser_reload.urls")))

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

