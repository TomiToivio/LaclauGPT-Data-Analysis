import io
import unittest

from multimodality.context_sources import fetch_review


class SourcesTest(unittest.TestCase):
    def test_api(self):
        def opener(request, timeout):
            self.assertIn("titles=Eduskuntavaalit", request.full_url)
            return io.BytesIO(
                b'{"query":{"pages":[{"extract":"fixture","revisions":[{"revid":42}]}]}}'
            )

        result = fetch_review("wikipedia", opener)
        self.assertEqual(result["revision"], 42)
        self.assertEqual(result["status"], "needs_review")

    def test_html(self):
        result = fetch_review(
            "vaalit",
            lambda *a, **k: io.BytesIO(
                b"<html><script>hidden</script><p>fixture</p></html>"
            ),
        )
        self.assertEqual(result["text"], "fixture")
        with self.assertRaises(ValueError):
            fetch_review("unknown")
