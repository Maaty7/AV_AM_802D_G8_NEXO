from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import CodigoVerificacion, Usuario
from .verificacion import hash_codigo


def crear_desafio_directo(usuario, codigo="123456", vencido=False, usado=False, intentos=0):
    """Crea un CodigoVerificacion directo en la BD, sin pasar por el endpoint — para probar casos puntuales sin depender del correo real."""
    ahora = timezone.now()
    return CodigoVerificacion.objects.create(
        usuario=usuario,
        codigo_hash=hash_codigo(codigo),
        expira_en=ahora - timedelta(minutes=1) if vencido else ahora + timedelta(minutes=10),
        ultimo_envio_en=ahora,
        usado=usado,
        intentos=intentos,
    )


class PruebaAPI(APITestCase):
    """Limpia la caché antes de cada test: el throttling guarda ahí sus contadores por IP."""

    def setUp(self):
        super().setUp()
        cache.clear()


class RegistroLoginTests(PruebaAPI):
    def test_registro_crea_usuario_y_devuelve_un_desafio_no_un_token(self):
        respuesta = self.client.post(
            reverse("registro"),
            {"email": "apoderado@example.com", "password": "clave12345", "nombre": "Ana"},
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertIn("desafio", respuesta.data)
        self.assertNotIn("token", respuesta.data)
        self.assertTrue(Usuario.objects.filter(email="apoderado@example.com").exists())

    def test_registro_envia_un_correo_con_el_codigo(self):
        self.client.post(
            reverse("registro"),
            {"email": "apoderado@example.com", "password": "clave12345", "nombre": "Ana"},
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("código", mail.outbox[0].subject.lower())
        self.assertEqual(mail.outbox[0].to, ["apoderado@example.com"])

    def test_registro_con_email_repetido_falla(self):
        Usuario.objects.create_user(email="apoderado@example.com", password="clave12345")

        respuesta = self.client.post(
            reverse("registro"),
            {"email": "apoderado@example.com", "password": "otraClave123"},
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_con_credenciales_correctas_devuelve_un_desafio_no_un_token(self):
        Usuario.objects.create_user(email="apoderado@example.com", password="clave12345")

        respuesta = self.client.post(
            reverse("login"),
            {"email": "apoderado@example.com", "password": "clave12345"},
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertIn("desafio", respuesta.data)
        self.assertNotIn("token", respuesta.data)

    def test_login_con_password_incorrecta_falla(self):
        Usuario.objects.create_user(email="apoderado@example.com", password="clave12345")

        respuesta = self.client.post(
            reverse("login"),
            {"email": "apoderado@example.com", "password": "otra_clave"},
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)


class VerificarCodigoTests(PruebaAPI):
    def setUp(self):
        super().setUp()
        self.usuario = Usuario.objects.create_user(email="apoderado@example.com", password="clave12345")

    def test_codigo_correcto_devuelve_token_y_marca_el_usuario_verificado(self):
        desafio = crear_desafio_directo(self.usuario, codigo="123456")

        respuesta = self.client.post(
            reverse("verificar-codigo"), {"desafio": str(desafio.desafio), "codigo": "123456"}
        )

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertIn("token", respuesta.data)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.verificado)

    def test_codigo_incorrecto_falla_y_suma_un_intento(self):
        desafio = crear_desafio_directo(self.usuario, codigo="123456")

        respuesta = self.client.post(
            reverse("verificar-codigo"), {"desafio": str(desafio.desafio), "codigo": "000000"}
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        desafio.refresh_from_db()
        self.assertEqual(desafio.intentos, 1)

    def test_codigo_vencido_falla(self):
        desafio = crear_desafio_directo(self.usuario, codigo="123456", vencido=True)

        respuesta = self.client.post(
            reverse("verificar-codigo"), {"desafio": str(desafio.desafio), "codigo": "123456"}
        )

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cinco_intentos_agotados_bloquea_incluso_con_el_codigo_correcto(self):
        desafio = crear_desafio_directo(self.usuario, codigo="123456")

        for _ in range(CodigoVerificacion.MAX_INTENTOS):
            self.client.post(
                reverse("verificar-codigo"), {"desafio": str(desafio.desafio), "codigo": "000000"}
            )

        desafio.refresh_from_db()
        self.assertEqual(desafio.intentos, CodigoVerificacion.MAX_INTENTOS)

        # El throttling (5/min por IP) ya cortaría este sexto intento con 429;
        # se limpia la caché para probar el bloqueo propio del desafío.
        cache.clear()
        respuesta = self.client.post(
            reverse("verificar-codigo"), {"desafio": str(desafio.desafio), "codigo": "123456"}
        )
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_un_codigo_ya_usado_no_se_puede_volver_a_verificar(self):
        desafio = crear_desafio_directo(self.usuario, codigo="123456")

        primera = self.client.post(
            reverse("verificar-codigo"), {"desafio": str(desafio.desafio), "codigo": "123456"}
        )
        self.assertEqual(primera.status_code, status.HTTP_200_OK)

        segunda = self.client.post(
            reverse("verificar-codigo"), {"desafio": str(desafio.desafio), "codigo": "123456"}
        )
        self.assertEqual(segunda.status_code, status.HTTP_400_BAD_REQUEST)

    def test_desafio_inexistente_falla(self):
        respuesta = self.client.post(
            reverse("verificar-codigo"),
            {"desafio": "00000000-0000-0000-0000-000000000000", "codigo": "123456"},
        )
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)


class ReenviarCodigoTests(PruebaAPI):
    def setUp(self):
        super().setUp()
        self.usuario = Usuario.objects.create_user(email="apoderado@example.com", password="clave12345")

    def test_reenviar_antes_de_60_segundos_falla(self):
        desafio = crear_desafio_directo(self.usuario, codigo="123456")

        respuesta = self.client.post(reverse("reenviar-codigo"), {"desafio": str(desafio.desafio)})

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(len(mail.outbox), 0)

    def test_reenviar_despues_de_60_segundos_envia_un_correo_nuevo_y_resetea_intentos(self):
        desafio = crear_desafio_directo(self.usuario, codigo="123456", intentos=3)
        desafio.ultimo_envio_en = timezone.now() - timedelta(seconds=61)
        desafio.save(update_fields=["ultimo_envio_en"])

        respuesta = self.client.post(reverse("reenviar-codigo"), {"desafio": str(desafio.desafio)})

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        desafio.refresh_from_db()
        self.assertEqual(desafio.intentos, 0)

    def test_reenviar_un_desafio_ya_usado_falla(self):
        desafio = crear_desafio_directo(self.usuario, codigo="123456", usado=True)
        desafio.ultimo_envio_en = timezone.now() - timedelta(seconds=61)
        desafio.save(update_fields=["ultimo_envio_en"])

        respuesta = self.client.post(reverse("reenviar-codigo"), {"desafio": str(desafio.desafio)})

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)


class FlujoCompletoTests(PruebaAPI):
    """Registro -> verificar con el código real enviado por correo -> token funciona."""

    def test_flujo_completo_de_registro_y_verificacion(self):
        respuesta_registro = self.client.post(
            reverse("registro"),
            {"email": "apoderado@example.com", "password": "clave12345", "nombre": "Ana"},
        )
        desafio = respuesta_registro.data["desafio"]

        # El código real nunca se devuelve en la respuesta — se extrae del cuerpo del correo (locmem en tests).
        cuerpo_correo = mail.outbox[0].body
        codigo = next(palabra for palabra in cuerpo_correo.split() if palabra.isdigit() and len(palabra) == 6)

        respuesta_verificar = self.client.post(
            reverse("verificar-codigo"), {"desafio": desafio, "codigo": codigo}
        )

        self.assertEqual(respuesta_verificar.status_code, status.HTTP_200_OK)
        self.assertIn("token", respuesta_verificar.data)


class ThrottlingTests(PruebaAPI):
    """Límite de peticiones por IP en los endpoints públicos de cuentas."""

    def setUp(self):
        super().setUp()
        self.usuario = Usuario.objects.create_user(email="apoderado@example.com", password="clave12345")

    def _post(self, nombre_url, datos, **extra):
        return self.client.post(reverse(nombre_url), datos, **extra)

    def _agotar(self, nombre_url, datos, limite, **extra):
        for i in range(limite):
            respuesta = self._post(nombre_url, datos, **extra)
            self.assertNotEqual(
                respuesta.status_code, status.HTTP_429_TOO_MANY_REQUESTS, f"petición {i + 1} bloqueada antes de tiempo"
            )
        return self._post(nombre_url, datos, **extra)

    def test_login_permite_10_por_minuto_y_bloquea_la_11(self):
        respuesta = self._agotar("login", {"email": "apoderado@example.com", "password": "malaClave"}, 10)
        self.assertEqual(respuesta.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_registro_permite_10_por_minuto_y_bloquea_la_11(self):
        respuesta = self._agotar("registro", {"email": "no-es-un-correo", "password": "x"}, 10)
        self.assertEqual(respuesta.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_verificar_permite_5_por_minuto_y_bloquea_la_6(self):
        datos = {"desafio": "00000000-0000-0000-0000-000000000000", "codigo": "123456"}
        respuesta = self._agotar("verificar-codigo", datos, 5)
        self.assertEqual(respuesta.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_reenviar_permite_10_por_minuto_y_bloquea_la_11(self):
        datos = {"desafio": "00000000-0000-0000-0000-000000000000"}
        respuesta = self._agotar("reenviar-codigo", datos, 10)
        self.assertEqual(respuesta.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_el_limite_es_por_ip(self):
        datos = {"email": "apoderado@example.com", "password": "malaClave"}
        self._agotar("login", datos, 10, REMOTE_ADDR="10.0.0.1")

        otra_ip = self._post("login", datos, REMOTE_ADDR="10.0.0.2")

        self.assertEqual(otra_ip.status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_limite_de_un_endpoint_no_afecta_a_otro(self):
        self._agotar("login", {"email": "apoderado@example.com", "password": "malaClave"}, 10)

        respuesta = self._post("registro", {"email": "no-es-un-correo", "password": "x"})

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_detras_del_tunel_usa_la_ip_del_cliente_de_x_forwarded_for(self):
        datos = {"email": "apoderado@example.com", "password": "malaClave"}
        bloqueada = self._agotar(
            "login", datos, 10, REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="203.0.113.5"
        )
        self.assertEqual(bloqueada.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        otro_cliente = self._post("login", datos, REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="203.0.113.9")

        self.assertEqual(otro_cliente.status_code, status.HTTP_400_BAD_REQUEST)

    def test_x_forwarded_for_desde_la_red_local_se_ignora(self):
        datos = {"email": "apoderado@example.com", "password": "malaClave"}
        self._agotar("login", datos, 10, REMOTE_ADDR="192.168.1.50", HTTP_X_FORWARDED_FOR="203.0.113.1")

        # Cambiar la cabecera no sirve para saltarse el límite.
        respuesta = self._post("login", datos, REMOTE_ADDR="192.168.1.50", HTTP_X_FORWARDED_FOR="203.0.113.2")

        self.assertEqual(respuesta.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
