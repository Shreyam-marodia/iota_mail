import json
import threading
import unittest
from http.server import HTTPServer
from unittest.mock import MagicMock, patch
from urllib.request import Request, urlopen

import app
import mail_sender


class VerifiedTeamSyncTests(unittest.TestCase):
    def setUp(self):
        self.registration = {
            "registration_id": "reg-123",
            "team_name": "IoTA Team",
            "m1_name": "Asha",
            "m1_email": "asha@example.test",
            "m2_name": "Dev",
            "m2_email": "dev@example.test",
            "suggestions_query": "Not copied",
            "payment_screenshot_url": "Not copied",
            "transaction_id": "Not copied",
            "upi_ref_id": "Not copied",
            "payment_status": "Not copied",
        }

    def test_payment_confirmation_sets_target_status_and_sent_flag(self):
        existing = {
            "registration_id": "reg-123",
            "payment_status": "FALSE",
            "query_email_sent": True,
            "payment_confirmation_email_sent": False,
            "imported_at": "2026-01-01T00:00:00+00:00",
        }
        with patch.object(app, "get_verified_team", return_value=existing), patch.object(
            app, "payments_supabase_request"
        ) as request:
            app.sync_verified_team(self.registration, payment_sent=True)

        payload = request.call_args.kwargs["payload"]
        self.assertEqual(payload["payment_status"], "TRUE")
        self.assertTrue(payload["payment_confirmation_email_sent"])
        self.assertEqual(payload["team_size"], 2)
        self.assertEqual(payload["imported_at"], existing["imported_at"])
        self.assertNotIn("query_email_sent", payload)
        self.assertEqual(request.call_args.kwargs["method"], "PATCH")
        for field in (
            "suggestions_query",
            "payment_screenshot_url",
            "transaction_id",
            "upi_ref_id",
        ):
            self.assertNotIn(field, payload)

    def test_first_sync_inserts_a_new_row_without_conflict_target(self):
        with patch.object(app, "get_verified_team", return_value=None), patch.object(
            app, "payments_supabase_request"
        ) as request:
            app.sync_verified_team(self.registration)

        query = request.call_args.args[0]
        payload = request.call_args.kwargs["payload"]
        self.assertEqual(query, {})
        self.assertEqual(request.call_args.kwargs["method"], "POST")
        self.assertTrue(payload["id"])
        self.assertEqual(payload["payment_status"], "FALSE")
        self.assertFalse(payload["payment_confirmation_email_sent"])
        self.assertNotIn("on_conflict", query)

    def test_query_email_flag_only_updates_original_database(self):
        with patch.object(
            app, "supabase_request", return_value=[{"registration_id": "reg-123"}]
        ) as request, patch.object(app, "payments_supabase_request") as payment_request:
            app.mark_registration_email_sent("reg-123", "query_email_sent")

        self.assertEqual(request.call_args.kwargs["method"], "PATCH")
        self.assertEqual(request.call_args.kwargs["payload"], {"query_email_sent": True})
        payment_request.assert_not_called()


class QueryReplyRouteTests(unittest.TestCase):
    def test_query_list_includes_reply_status(self):
        registration = {
            "registration_id": "reg-123",
            "m1_name": "Asha",
            "m1_email": "asha@example.test",
            "m2_name": None,
            "m2_email": None,
            "suggestions_query": "How do I update my team?",
            "query_email_sent": True,
        }
        server = HTTPServer(("127.0.0.1", 0), app.DashboardHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(app, "supabase_request", return_value=[registration]) as request:
                with urlopen(
                    f"http://127.0.0.1:{server.server_port}/api/registrations?offset=0"
                ) as response:
                    result = json.loads(response.read().decode("utf-8"))
                self.assertEqual(response.status, 200)

            self.assertIn("query_email_sent", request.call_args.args[0]["select"])
            self.assertTrue(result["registrations"][0]["query_email_sent"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_query_reply_never_calls_second_database(self):
        registration = {
            "registration_id": "reg-123",
            "m1_name": "Asha",
            "m1_email": "asha@example.test",
            "m2_name": None,
            "m2_email": None,
            "suggestions_query": "How do I update my team?",
        }
        server = HTTPServer(("127.0.0.1", 0), app.DashboardHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(app, "supabase_request", return_value=[registration]), patch.object(
                app, "send_reply"
            ) as send, patch.object(
                app, "mark_registration_email_sent"
            ) as mark_sent, patch.object(
                app, "payments_supabase_request", side_effect=AssertionError("second DB called")
            ):
                body = json.dumps(
                    {
                        "registration_id": "reg-123",
                        "recipient_email": "asha@example.test",
                        "reply": "Please update it in your profile.",
                    }
                ).encode("utf-8")
                request = Request(
                    f"http://127.0.0.1:{server.server_port}/api/replies",
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(request) as response:
                    result = json.loads(response.read().decode("utf-8"))
                self.assertEqual(response.status, 200)
                self.assertIn("original database", result["message"])
                send.assert_called_once()
                mark_sent.assert_called_once_with("reg-123", "query_email_sent")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


class PaymentConfirmationEmailTests(unittest.TestCase):
    def test_email_fields_are_html_escaped(self):
        smtp = MagicMock()
        manager = MagicMock()
        manager.__enter__.return_value = smtp
        with patch.object(mail_sender, "SENDER_EMAIL", "sender@example.test"), patch.object(
            mail_sender, "SMTP_PASSWORD", "test-only"
        ), patch.object(mail_sender.smtplib, "SMTP_SSL", return_value=manager):
            mail_sender.send_payment_confirmation(
                "asha@example.test",
                "<Asha>",
                "<Team>",
                "reg-123",
                "Innovatia",
                "1500",
                "<Payment confirmed>",
            )

        message = smtp.send_message.call_args.args[0]
        html_body = next(
            part.get_content()
            for part in message.iter_parts()
            if part.get_content_type() == "text/html"
        )
        self.assertIn("&lt;Asha&gt;", html_body)
        self.assertIn("&lt;Payment confirmed&gt;", html_body)
        self.assertNotIn("<Payment confirmed>", html_body)

    def test_slot_change_email_uses_separate_html_template(self):
        smtp = MagicMock()
        manager = MagicMock()
        manager.__enter__.return_value = smtp
        with patch.object(mail_sender, "SENDER_EMAIL", "sender@example.test"), patch.object(
            mail_sender, "SMTP_PASSWORD", "test-only"
        ), patch.object(mail_sender.smtplib, "SMTP_SSL", return_value=manager):
            mail_sender.send_slot_change_confirmation(
                "asha@example.test",
                "<Asha>",
                "<Asha>, Dev",
                "<Team>",
                "reg-123",
                "Innovatia",
                "1500 INR",
                "<Approved> move request",
            )

        message = smtp.send_message.call_args.args[0]
        html_body = next(
            part.get_content()
            for part in message.iter_parts()
            if part.get_content_type() == "text/html"
        )
        self.assertIn("9 January 2027", html_body)
        self.assertIn("16 January 2027", html_body)
        self.assertIn("&lt;Asha&gt;", html_body)
        self.assertIn("&lt;Approved&gt; move request", html_body)
        self.assertNotIn("<Approved> move request", html_body)


if __name__ == "__main__":
    unittest.main()
