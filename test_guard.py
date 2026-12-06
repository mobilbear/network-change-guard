import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch
import NetworkChangeGuard as g


def demo():
    """Run the default path with all Windows and network calls replaced."""
    w = Mock()
    w.current.return_value = (bytes(16), 'Demo-WiFi')
    log = io.StringIO()
    alerts = []
    with patch.object(g.C, 'windll', Mock(), create=True) as win, patch.multiple(
        g, WLAN=lambda: w, ip=lambda: '192.0.2.10', country=lambda _: 'SG',
        targets=lambda: {4200: 'cmd.exe'}, ipwatch=lambda *args: None,
        zone=Mock(side_effect=['Singapore Standard Time'] * 2 + ['China Standard Time']),
        popup=alerts.append, network=Mock(), kill=Mock()
    ), patch('sys.stdin', io.StringIO('\n')), redirect_stdout(log):
        win.kernel32.GetStdHandle.return_value = 0
        g.main()
        g.network.assert_not_called()
        g.kill.assert_not_called()
    return log.getvalue(), alerts[0]


class TestGuard(unittest.TestCase):
    def test_dry_run(self):
        log, alert = demo()
        self.assertIn('ARMED DRY RUN', log)
        self.assertIn('Keep password', alert)

    def test_country(self):
        for cc in ['JP', 'SG']:
            with patch.object(g,'ip',return_value='192.0.2.2'), patch.object(g,'country',return_value=cc):
                self.assertEqual(g.sample('192.0.2.1','SG')[1], 'JP' if cc=='JP' else None)

    def test_disagreement(self):
        with patch.object(g,'lookup',return_value=dict(ip='192.0.2.1',success=True,country='SG',country_code='JP')):
            with self.assertRaises(ValueError):
                g.country('192.0.2.1')

    def test_changed_profile(self):
        w = Mock()
        with self.assertRaises(ValueError):
            g.network(w,(bytes(16),'Demo'),True)
        w.api.WlanDeleteProfile.assert_not_called()
        w.api.WlanDisconnect.assert_not_called()

    def test_actions(self):
        for delete in (False, True):
            w = Mock()
            target = (bytes(16),'Demo')
            w.current.return_value = target
            with patch.object(g.time,'sleep'):
                g.network(w,target,delete)
            w.api.WlanDisconnect.assert_called_once()
            self.assertEqual(w.api.WlanDeleteProfile.called,delete)

    def test_languages(self):
        self.assertEqual(g.LANG, 'en')
        self.assertEqual(set(g.MESSAGES), set("en zh fr es ru ar ja".split()))
        for lang, catalog in g.MESSAGES.items():
            with self.subTest(lang=lang), patch.object(g, 'LANG', lang):
                self.assertEqual(catalog.keys(), g.MESSAGES['en'].keys())
                self.assertTrue(all(catalog.values()))
                log, alert = demo()
                self.assertIn(catalog['armed'], log)
                self.assertIn(catalog['keep'], alert)
                self.assertIn('LIVE FORGET SG', log)
