"""Middleware propio del backend de NEXO."""
from django.http import Http404

HOSTS_LOCALES = {"localhost", "127.0.0.1", "[::1]"}
IPS_LOOPBACK = {"127.0.0.1", "::1"}


def es_peticion_local(request) -> bool:
    """
    True solo si la petición viene de la propia máquina, sin pasar por un proxy.

    El agente de ngrok también se conecta desde 127.0.0.1, así que no basta con
    REMOTE_ADDR: además se exige que el Host sea localhost/127.0.0.1 (ngrok
    manda el dominio público) y que no venga X-Forwarded-For (ngrok lo agrega).
    """
    if request.META.get("REMOTE_ADDR") not in IPS_LOOPBACK:
        return False
    if request.META.get("HTTP_X_FORWARDED_FOR"):
        return False
    host = request.META.get("HTTP_HOST", "")
    if host.startswith("["):
        host = host.split("]", 1)[0] + "]"
    else:
        host = host.split(":", 1)[0]
    return host.lower() in HOSTS_LOCALES


class AdminSoloLocalMiddleware:
    """/admin/ responde solo en local; desde la red local o el túnel devuelve 404."""

    PREFIJO = "/admin/"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ruta = request.path_info
        if (ruta == self.PREFIJO.rstrip("/") or ruta.startswith(self.PREFIJO)) and not es_peticion_local(request):
            raise Http404()
        return self.get_response(request)
