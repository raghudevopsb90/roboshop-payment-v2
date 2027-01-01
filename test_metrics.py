import unittest

from fastapi.testclient import TestClient

import main


class MetricsTest(unittest.TestCase):
    def setUp(self):
        # Not used as a context manager, so the RabbitMQ startup hook does not run.
        self.client = TestClient(main.app, raise_server_exceptions=False)

    def scrape(self):
        res = self.client.get("/metrics")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.headers["content-type"].startswith("text/plain"))
        return res.text

    def pay(self, user_url):
        original = main.USER_URL
        main.USER_URL = user_url
        try:
            return self.client.post("/payment/process", json={"userId": "u1", "cityId": 1})
        finally:
            main.USER_URL = original

    def test_serves_python_runtime_metrics(self):
        self.assertIn("python_info{", self.scrape())

    def test_counts_and_times_requests(self):
        # Nothing listens on port 1, so the user service is unavailable.
        self.assertEqual(self.pay("http://127.0.0.1:1").status_code, 503)
        body = self.scrape()
        labels = 'method="POST",route="/payment/process",status="503"'
        self.assertIn(f"http_requests_total{{{labels}}} 1.0", body)
        self.assertIn(f"http_request_duration_seconds_count{{{labels}}} 1.0", body)

    def test_handler_crash_is_counted_as_500(self):
        # An invalid port raises httpx.InvalidURL, which the handler does not catch.
        self.assertEqual(self.pay("http://127.0.0.1:notaport").status_code, 500)
        self.assertIn(
            'http_requests_total{method="POST",route="/payment/process",status="500"} 1.0',
            self.scrape(),
        )

    def test_unknown_paths_share_one_route_label(self):
        self.client.get("/no-such-path")
        body = self.scrape()
        self.assertIn('http_requests_total{method="GET",route="unmatched",status="404"} 1.0', body)
        self.assertNotIn("no-such-path", body)

    def test_health_and_scrapes_are_not_counted(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.scrape()
        body = self.scrape()
        self.assertNotIn('route="/health"', body)
        self.assertNotIn('route="/metrics"', body)


if __name__ == "__main__":
    unittest.main()
