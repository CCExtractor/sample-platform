"""Contains tests related to the utility helpers."""

from unittest import mock

from tests.base import BaseTestCase, MockResponse


class TestUtility(BaseTestCase):
    """Test utility helpers."""

    @mock.patch('utility.path')
    def test_serve_file_download(self, mock_path):
        """Test function serve_file_download."""
        from utility import serve_file_download

        response = serve_file_download('to_download', 'folder')

        self.assertEqual(response.status_code, 302)
        self.assertEqual(1, mock_path.join.call_count)

    @mock.patch('utility.cache_has_expired', return_value=True)
    @mock.patch('flask.g.log.critical')
    @mock.patch('requests.get', return_value=MockResponse({}, 200))
    def test_get_cached_web_hook_blocks_invalid_response(self, mock_get, mock_critical, mock_is_cached_expired):
        """Test function get_cached_web_hook_blocks if GitHub response is invalid."""
        from utility import get_cached_web_hook_blocks

        cached_web_hook_blocks = get_cached_web_hook_blocks()

        mock_get.assert_called_once()
        mock_critical.assert_called_once_with("Failed to retrieve hook IP's from GitHub! API returned {}")

    @mock.patch('flask.g.log')
    @mock.patch('utility.abort')
    @mock.patch('utility.is_github_web_hook_ip', return_value=False)
    @mock.patch('utility.ip_address')
    def test_request_from_github_invalid_request(self, mock_ip_address, mock_is_github_ip, mock_abort, mock_log):
        """Test request_from_github decorator when request is invalid."""
        from utility import request_from_github

        @request_from_github()
        def example_function(*args, **kwargs):
            return "Test Success"

        response = example_function()

        mock_ip_address.assert_called_once()
        mock_is_github_ip.assert_called_once()
        self.assertEqual(mock_abort.call_count, 7)
        self.assertEqual(response, "Test Success")

    def test_is_valid_signature_accepts_sha256(self):
        """Test that a matching X-Hub-Signature-256 value is accepted."""
        import hashlib
        import hmac

        from utility import is_valid_signature

        data = b'{"zen": "Keep it logically awesome."}'
        digest = hmac.new(b'secret', msg=data, digestmod=hashlib.sha256).hexdigest()
        self.assertTrue(is_valid_signature(f'sha256={digest}', data, 'secret'))
        self.assertFalse(is_valid_signature(f'sha256={digest}', data, 'other-secret'))

    def test_is_valid_signature_rejects_malformed_headers(self):
        """Test that malformed or unexpected signature headers are rejected instead of raising."""
        import hmac

        from utility import is_valid_signature

        data = b'{}'
        md5_digest = hmac.new(b'secret', msg=data, digestmod='md5').hexdigest()
        sha1_digest = hmac.new(b'secret', msg=data, digestmod='sha1').hexdigest()
        for header in (None, '', 'sha256', 'new=abc', 'unknown=abc', 'sha256=\u00e9',
                       f'md5={md5_digest}', f'sha1={sha1_digest}'):
            self.assertFalse(is_valid_signature(header, data, 'secret'), header)

    def test_is_valid_signature_robustness(self):
        """Test is_valid_signature against non-string headers, str payloads, bytes keys, and None inputs."""
        import hashlib
        import hmac

        from utility import is_valid_signature

        key = "secret_key_123"
        payload = b'{"ref": "refs/heads/master"}'
        mac = hmac.new(b"secret_key_123", payload, hashlib.sha256)
        valid_header = f"sha256={mac.hexdigest()}"

        # Valid signature with str payload and bytes key
        self.assertTrue(
            is_valid_signature(valid_header, payload.decode(), key))
        self.assertTrue(
            is_valid_signature(valid_header, payload, b"secret_key_123"))

        # Non-string header
        self.assertFalse(is_valid_signature(12345, payload, key))

        # None or invalid data or key
        self.assertFalse(is_valid_signature(valid_header, None, key))
        self.assertFalse(is_valid_signature(valid_header, payload, None))
        self.assertFalse(is_valid_signature(valid_header, payload, 12345))
        self.assertFalse(is_valid_signature(valid_header, 12345, key))

    def test_split_upload_name(self):
        """Test that names keep their script while extensions stay path-safe."""
        from utility import split_upload_name

        cases = {
            'clip.ts': ('clip', '.ts'),
            '字幕.ts': ('字幕', '.ts'),
            '字幕': ('字幕', ''),
            'clip.字幕': ('clip.字幕', ''),
            '../../字幕.ts': ('字幕', '.ts'),
            'C:\\videos\\字幕.ts': ('字幕', '.ts'),
            '\U0001f600.ts': ('_', '.ts'),
            '...': ('', ''),
            '': ('', ''),
        }
        for filename, expected in cases.items():
            self.assertEqual(split_upload_name(filename), expected, filename)
