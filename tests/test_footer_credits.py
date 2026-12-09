"""Valida a identidade e os créditos públicos do rodapé LSD sem banco de dados."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class FooterCredits(unittest.TestCase):
    def test_developers_and_lsd_link(self):
        html = (ROOT / 'frontend/templates/home.html').read_text(encoding='utf-8')
        footer = html.split('<footer class="site-footer">', 1)[1].split('</footer>', 1)[0]

        self.assertIn('© 2026 LSD - Laboratório de Sistemas e Dados', footer)
        credits = re.search(r'<p><strong>Desenvolvido por</strong> (.*?)</p>', footer, re.DOTALL)
        self.assertIsNotNone(credits)
        links = re.findall(
            r'<a href="([^"]+)" target="_blank" rel="noopener noreferrer">([^<]+)</a>',
            credits.group(1),
        )
        self.assertEqual(links, [
            ('https://github.com/socratesmarques', 'Sócrates Marques'),
            ('https://github.com/Gabriel-msv', 'Mário Gabriel'),
            ('https://github.com/wndelix', 'Wendel Peterson'),
            ('https://github.com/Bryan9895', 'Bryan William'),
        ])
        self.assertEqual(credits.group(1).count('<a '), 4)
        self.assertEqual(
            re.sub(r'<[^>]+>', '', credits.group(1)),
            'Sócrates Marques, Mário Gabriel, Wendel Peterson e Bryan William',
        )

        self.assertIn('https://lsd.maranguape.ifce.edu.br/', footer)
        self.assertIn('rel="noopener noreferrer"', footer)
        self.assertIn("filename='img/lsd-logo.svg'", footer)
        self.assertIn('alt="Logotipo do Laboratório de Sistemas e Dados"', footer)
        self.assertNotIn('<nav', footer)
        self.assertNotIn('Contato', footer)

        logo = (ROOT / 'frontend/static/img/lsd-logo.svg').read_text(encoding='utf-8')
        self.assertIn('<svg', logo)
        self.assertIn('</svg>', logo)

    def test_no_snow_or_decorative_footer_gradient(self):
        html = (ROOT / 'frontend/templates/home.html').read_text(encoding='utf-8')
        css = (ROOT / 'frontend/static/main.css').read_text(encoding='utf-8')
        shared = (ROOT / 'frontend/static/shared.js').read_text(encoding='utf-8')
        footer = css.split('.site-footer {', 1)[1].split('}', 1)[0]
        self.assertIn('background: var(--ink);', footer)
        self.assertNotIn('gradient(', footer)
        self.assertNotIn('id="neve"', html)
        self.assertNotIn('snow-toggle', css)
        self.assertNotIn('snowfall', css)
        self.assertNotIn('snowToggle', shared)
        self.assertFalse((ROOT / 'frontend/static/snow.js').exists())

    def test_responsive_styles(self):
        css = (ROOT / 'frontend/static/main.css').read_text(encoding='utf-8')
        self.assertIn('.site-footer {', css)
        self.assertIn('.site-footer__content {', css)
        self.assertIn('.site-footer__brand img {', css)
        self.assertIn('.site-footer__bottom {', css)
        self.assertIn('.site-footer__bottom p {', css)
        self.assertIn('.site-footer__bottom a {', css)
        self.assertIn('.site-footer__bottom a:focus-visible {', css)
        self.assertIn('@media (max-width: 620px)', css)


if __name__ == '__main__':
    unittest.main()
