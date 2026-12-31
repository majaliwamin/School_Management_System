"""No real message is sent in these tests."""
import json,unittest,urllib.parse
from unittest.mock import patch,MagicMock
from app.modules.messaging import send_to_provider,configuration
class MessagingTests(unittest.TestCase):
    def test_sms_and_whatsapp_request(self):
        cfg={'sid':'AC'+'a'*32,'secret':'test-not-real','SMS':'+15005550006','WhatsApp':'whatsapp:+15005550006','template':'HX'+'b'*32}
        provider=MagicMock()
        provider.open.return_value.__enter__.return_value.read.return_value=json.dumps({'sid':'SM'+'c'*32,'status':'queued'}).encode()
        with patch('urllib.request.build_opener',return_value=provider):
            for channel in ('SMS','WhatsApp'):
                self.assertEqual(send_to_provider(cfg,channel,'+265000000000','Test only')[1],'queued')
                req=provider.open.call_args.args[0]
                self.assertTrue(req.full_url.startswith('https://api.twilio.com/'))
                form=urllib.parse.parse_qs(req.data.decode())
                self.assertEqual(form['To'],['+265000000000'] if channel=='SMS' else ['whatsapp:+265000000000'])
                self.assertIn('Body' if channel=='SMS' else 'ContentSid',form)
    def test_demo_ignores_provider_credentials(self):
        with patch.dict('os.environ',{'SMS_DEMO_MODE':'1','SMS_NOTIFICATION_PROVIDER':'twilio','SMS_TWILIO_ACCOUNT_SID':'AC'+'a'*32,'SMS_TWILIO_AUTH_TOKEN':'fake'}):
            self.assertEqual(configuration(),{})
