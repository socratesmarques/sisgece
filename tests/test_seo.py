import json
import re
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from backend.app import app, public_site_url


ORIGIN = "https://publicacao.test:8003"


class Seo(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.enterContext(patch.dict(app.config, PUBLIC_SITE_URL=ORIGIN + "/", GOOGLE_SITE_VERIFICATION=""))

    def test_canonical_metadata_uses_configuration(self):
        response = self.client.get("/?campanha=exemplo", base_url="https://outro-host.test")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("X-Robots-Tag", response.headers)
        html = response.get_data(as_text=True)
        title = "SISGESE Maranguape | IFCE Campus Maranguape"
        self.assertIn(f"<title>{title}</title>", html)
        self.assertIn('alt="SISGESE"', html)
        self.assertIn('<meta property="og:site_name" content="SISGESE">', html)
        self.assertIn('<meta name="description" content="Solicite a entrada ou a saída', html)
        self.assertIn(f'<link rel="canonical" href="{ORIGIN}/">', html)
        self.assertIn(f'<meta property="og:title" content="{title}">', html)
        self.assertIn(f'<meta property="og:url" content="{ORIGIN}/">', html)
        self.assertIn(f'<meta property="og:image" content="{ORIGIN}/static/img/ifce-logo.374f13b.png">', html)
        self.assertIn('href="/static/img/sisgece-icone.svg"', html)
        self.assertRegex(html, r'<div id="recibo"[^>]+\bdata-nosnippet\b')
        self.assertNotIn("google-site-verification", html)
        self.assertNotIn("outro-host.test", html)
        self.assertNotIn("campanha=exemplo", html)
        structured = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])
        self.assertEqual(structured["@type"], "WebSite")
        self.assertEqual(structured["url"], ORIGIN + "/")
        self.assertEqual(structured["name"], "SISGESE")
        self.assertEqual(structured["alternateName"], "Sistema de Gerenciamento de Entrada e Saída de Estudantes")

    def test_only_homepage_in_discovery_files(self):
        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.mimetype, "text/plain")
        self.assertEqual(robots.get_data(as_text=True), f"User-agent: *\nAllow: /\nSitemap: {ORIGIN}/sitemap.xml\n")
        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.mimetype, "application/xml")
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        urls = ET.fromstring(sitemap.data).findall("s:url/s:loc", ns)
        self.assertEqual([url.text for url in urls], [ORIGIN + "/"])

    def test_internal_pages_and_api_responses_are_noindex(self):
        app.config["GOOGLE_SITE_VERIFICATION"] = "valor-de-teste"
        self.assertIn('name="google-site-verification" content="valor-de-teste"', self.client.get("/").text)
        staff = self.client.get("/equipe")
        self.assertEqual(staff.headers["X-Robots-Tag"], "noindex")
        self.assertIn("<title>Área do funcionário · SISGESE</title>", staff.text)
        self.assertIn('alt="SISGESE"', staff.text)
        self.assertIn('<meta name="robots" content="noindex">', staff.text)
        for metadata in ("canonical", "og:url", "application/ld+json", "google-site-verification"):
            self.assertNotIn(metadata, staff.text)
        with patch("backend.app.query") as query:
            query.return_value.fetchone.return_value = None
            private = self.client.get("/api/pedidos/123")
        self.assertEqual(private.status_code, 401)
        self.assertEqual(private.headers["X-Robots-Tag"], "noindex")
        self.assertEqual(private.headers["Cache-Control"], "no-store")
        for path in ("/api/notificacoes/config", "/rota-inexistente"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).headers["X-Robots-Tag"], "noindex")

    def test_notification_tab_is_text_only_and_keeps_unread_counter(self):
        staff = self.client.get("/equipe").text
        tab = re.search(r'<button id="ver-notificacoes"[^>]*>(.*?)</button>', staff, re.S)
        self.assertIsNotNone(tab)
        self.assertNotIn("<svg", tab[1])
        self.assertIn("Notificações", tab[1])
        self.assertIn('id="push-count"', tab[1])
        self.assertIn('id="notificacoes"', staff)

    def test_without_canonical_origin_does_not_advertise_site(self):
        app.config.update(PUBLIC_SITE_URL=None, GOOGLE_SITE_VERIFICATION="valor-de-teste")
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertEqual(home.headers["X-Robots-Tag"], "noindex")
        self.assertNotIn('rel="canonical"', home.text)
        self.assertNotIn("google-site-verification", home.text)
        self.assertNotIn("Sitemap:", self.client.get("/robots.txt").text)
        self.assertEqual(self.client.get("/sitemap.xml").status_code, 404)

    def test_origin_must_be_an_https_origin(self):
        self.assertEqual(public_site_url(" https://PUBLICACAO.test:8003/ "), ORIGIN + "/")
        for invalid in ("", "http://publicacao.test", "https://publicacao.test:99999",
                        "https://publicacao.test:0", "https://publicacao.test/extra",
                        "https://publicacao.test/?a=b", "https://publicacao.test/#anchor",
                        "https://usuario@publicacao.test", "https://localhost", "https://a..test"):
            with self.subTest(url=invalid):
                self.assertIsNone(public_site_url(invalid))
