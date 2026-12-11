import unittest
from app.provider_policy import validate_provider_endpoint, provider_configuration_status


class ProviderEndpointValidationTests(unittest.TestCase):
    def test_remote_https_endpoint_is_normalized(self):
        result = validate_provider_endpoint('https://api.example.test/v1/')
        self.assertEqual(result['base_url'], 'https://api.example.test/v1')
        self.assertEqual(result['models_path'], 'https://api.example.test/v1/models')
        self.assertEqual(result['api_style'], 'openai-compatible')

    def test_local_http_is_allowed(self):
        self.assertEqual(validate_provider_endpoint('http://localhost:8000/v1')['transport_security'], 'local-http')

    def test_remote_http_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'HTTPS'):
            validate_provider_endpoint('http://api.example.test/v1')

    def test_url_embedded_credentials_query_and_fragment_are_rejected(self):
        for url in ('https://user:pass@example.test/v1', 'https://example.test/v1?token=x', 'https://example.test/v1#frag'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_provider_endpoint(url)

    def test_status_never_exposes_secret_and_does_not_claim_live_check(self):
        result = provider_configuration_status({'id': 2, 'name': 'Private', 'base_url': 'https://api.example.test/v1',
                                                 'api_key': 'super-secret', 'enabled': 1}, 4, '2026-12-10T00:00:00Z')
        self.assertEqual(result['status'], 'catalogued')
        self.assertTrue(result['credential_configured'])
        self.assertFalse(result['live_connectivity_checked'])
        self.assertNotIn('api_key', result)
        self.assertNotIn('super-secret', str(result))

    def test_invalid_endpoint_is_reported_without_throwing(self):
        result = provider_configuration_status({'id': 1, 'name': 'Bad', 'base_url': 'http://remote.test', 'api_key': 'x'}, 0)
        self.assertEqual(result['status'], 'invalid_configuration')
        self.assertFalse(result['endpoint_valid'])


if __name__ == '__main__':
    unittest.main()
