
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.conf.urls.i18n import i18n_patterns

from fact_app.views import (
    assetlinks_json,
    favicon_ico,
    llms_full_txt,
    llms_txt,
    manifest_json,
    offline_view,
    robots_txt,
    service_worker_js,
    sitemap_xml,
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('favicon.ico', favicon_ico, name='favicon-ico'),
    path('robots.txt', robots_txt, name='robots-txt'),
    path('sitemap.xml', sitemap_xml, name='sitemap-xml'),
    path('llms.txt', llms_txt, name='llms-txt'),
    path('llms-full.txt', llms_full_txt, name='llms-full-txt'),
    path('manifest.json', manifest_json, name='manifest-json'),
    path('sw.js', service_worker_js, name='service-worker-js'),
    path('.well-known/assetlinks.json', assetlinks_json, name='assetlinks-json'),
    path('offline', offline_view, name='offline'),
]

urlpatterns += i18n_patterns(
    path('', include('fact_app.urls')),
)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)