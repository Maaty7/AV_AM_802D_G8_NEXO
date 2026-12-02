"""Límite de intentos por IP para los endpoints públicos de cuentas."""
from rest_framework.throttling import ScopedRateThrottle

IPS_LOOPBACK = {"127.0.0.1", "::1"}


class ThrottlePorIP(ScopedRateThrottle):
    """
    ScopedRateThrottle que identifica al cliente por su IP real.

    Detrás del túnel de ngrok todas las peticiones llegan desde 127.0.0.1, así
    que en ese caso se usa la última IP de X-Forwarded-For (la que agrega
    ngrok). Esa cabecera solo se cree cuando la conexión viene de la propia
    máquina: un cliente de la red local no puede falsificarla para saltarse
    el límite.
    """

    def get_ident(self, request):
        remote_addr = request.META.get("REMOTE_ADDR", "")
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if remote_addr in IPS_LOOPBACK and xff:
            ultima = xff.split(",")[-1].strip()
            if ultima:
                return ultima
        return remote_addr
