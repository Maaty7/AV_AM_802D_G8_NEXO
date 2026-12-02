from django.test import TestCase, override_settings

TUNEL = "ejemplo-tunel.ngrok-free.app"


@override_settings(ALLOWED_HOSTS=["localhost", "127.0.0.1", "192.168.1.50", TUNEL])
class AdminSoloLocalTests(TestCase):
    """/admin/ solo responde desde la propia máquina; desde la red o el túnel da 404."""

    def get(self, ruta="/admin/", **extra):
        return self.client.get(ruta, **extra)

    def test_desde_localhost_responde(self):
        respuesta = self.get(REMOTE_ADDR="127.0.0.1", HTTP_HOST="localhost:8000")
        self.assertEqual(respuesta.status_code, 302)  # redirige al login del admin

    def test_desde_127_0_0_1_responde(self):
        respuesta = self.get("/admin/login/", REMOTE_ADDR="127.0.0.1", HTTP_HOST="127.0.0.1:8000")
        self.assertEqual(respuesta.status_code, 200)

    def test_desde_el_tunel_da_404(self):
        # El agente de ngrok se conecta desde 127.0.0.1, pero con el Host público y X-Forwarded-For.
        respuesta = self.get(REMOTE_ADDR="127.0.0.1", HTTP_HOST=TUNEL, HTTP_X_FORWARDED_FOR="203.0.113.5")
        self.assertEqual(respuesta.status_code, 404)

    def test_desde_el_tunel_con_host_falsificado_da_404(self):
        respuesta = self.get(REMOTE_ADDR="127.0.0.1", HTTP_HOST="localhost", HTTP_X_FORWARDED_FOR="203.0.113.5")
        self.assertEqual(respuesta.status_code, 404)

    def test_host_del_tunel_sin_x_forwarded_for_da_404(self):
        respuesta = self.get(REMOTE_ADDR="127.0.0.1", HTTP_HOST=TUNEL)
        self.assertEqual(respuesta.status_code, 404)

    def test_desde_la_red_local_da_404(self):
        respuesta = self.get(REMOTE_ADDR="192.168.1.50", HTTP_HOST="192.168.1.50:8000")
        self.assertEqual(respuesta.status_code, 404)

    def test_desde_la_red_local_con_host_localhost_da_404(self):
        respuesta = self.get(REMOTE_ADDR="192.168.1.50", HTTP_HOST="localhost")
        self.assertEqual(respuesta.status_code, 404)

    def test_subrutas_del_admin_tambien_dan_404(self):
        respuesta = self.get("/admin/login/", REMOTE_ADDR="127.0.0.1", HTTP_HOST=TUNEL, HTTP_X_FORWARDED_FOR="1.2.3.4")
        self.assertEqual(respuesta.status_code, 404)

    def test_sin_barra_final_tambien_da_404(self):
        respuesta = self.get("/admin", REMOTE_ADDR="192.168.1.50", HTTP_HOST="192.168.1.50")
        self.assertEqual(respuesta.status_code, 404)

    def test_la_api_sigue_respondiendo_por_el_tunel(self):
        respuesta = self.client.post(
            "/api/cuentas/login/",
            {},
            REMOTE_ADDR="127.0.0.1",
            HTTP_HOST=TUNEL,
            HTTP_X_FORWARDED_FOR="203.0.113.5",
        )
        self.assertEqual(respuesta.status_code, 400)
