import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.main import (
    GENBLAZE_MAX_ATTEMPTS,
    genblaze_chat,
    genblaze_retry_policy,
    google_image_provider,
    verifier_chat,
)


class GenblazeIntegrationTests(unittest.TestCase):
    def test_retry_policy_is_bounded(self) -> None:
        policy = genblaze_retry_policy()

        self.assertEqual(policy.max_attempts, GENBLAZE_MAX_ATTEMPTS)
        self.assertEqual(policy.max_attempts, 4)

    @patch("genblaze_openai.chat")
    def test_openai_chat_uses_rate_limit_retry_policy(self, mock_chat) -> None:
        mock_chat.return_value = SimpleNamespace(text='{"answer":"ready"}')

        result = genblaze_chat(
            messages=[{"role": "user", "content": "test"}],
            system="Return JSON.",
        )

        self.assertEqual(result, {"answer": "ready"})
        self.assertEqual(mock_chat.call_args.kwargs["retry_policy"].max_attempts, 4)

    @patch("genblaze_google.chat")
    def test_google_verifier_uses_rate_limit_retry_policy(self, mock_chat) -> None:
        mock_chat.return_value = SimpleNamespace(text='{"verified":true}')

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=False):
            result, provider, model = verifier_chat(
                prompt="Verify this.",
                system="Return JSON.",
            )

        self.assertEqual(result, {"verified": True})
        self.assertEqual(provider, "Google")
        self.assertTrue(model.startswith("gemini-"))
        self.assertEqual(mock_chat.call_args.kwargs["retry_policy"].max_attempts, 4)

    def test_google_image_provider_uses_native_genblaze_adapter(self) -> None:
        from genblaze_google import GeminiImageProvider

        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}, clear=False):
                provider = google_image_provider(Path(directory))

            self.assertIsInstance(provider, GeminiImageProvider)
            self.assertEqual(provider.name, "google-gemini-image")
            self.assertEqual(provider._api_key, "test-key")
            self.assertEqual(provider._output_dir, Path(directory))
            self.assertEqual(provider.retry_policy.max_attempts, 4)


if __name__ == "__main__":
    unittest.main()
