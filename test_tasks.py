"""No services needed: python -m unittest test_tasks"""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import tasks

INPUT = {"name": "Ann", "check_in": "2030-01-01", "check_out": "2030-01-03", "adults": 2, "children": 0, "room_names": ["Mint"]}
BOOKED = {"success": True, "booking_data": {
    "id": "9F2C41AB", "guest_name": "Ann", "contact_number": "123", "check_in": "2030-01-01", "check_out": "2030-01-03",
    "adults": 2, "children": 0, "room_names": ["Mint"], "total_price": "201.00"}}
PAYLOAD = {"entry": [{"changes": [{"value": {
    "contacts": [{"profile": {"name": "Ann"}}],
    "messages": [{"id": "m1", "from": "123", "type": "text", "text": {"body": "yes"}}]}}]}]}


class CreateBookingToolTest(unittest.TestCase):
    def run_tool(self, send_error=None, **create):
        """Run the webhook; return create_booking's arguments, the WhatsApp text and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="create_booking", input=INPUT)
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "store_user", return_value=SimpleNamespace(id=7)), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "create_booking", **create) as create_booking, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        send.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        return create_booking.call_args.kwargs, send.call_args.args[0]["text"]["body"], saved

    def test_booked(self):
        kwargs, text, saved = self.run_tool(return_value=BOOKED)
        self.assertEqual((kwargs["booked_by_user_id"], kwargs["guest_name"], kwargs["contact_number"]), (7, "Ann", "123"))
        self.assertIn("9F2C41AB", text)
        self.assertEqual(saved, BOOKED)

    def test_rejected(self):
        _, text, saved = self.run_tool(return_value={"success": False, "reason": "Already booked: Mint."})
        self.assertIn("Already booked: Mint.", text)
        self.assertFalse(saved["success"])

    def test_crash_still_replies(self):
        _, text, saved = self.run_tool(side_effect=RuntimeError("db down"))
        self.assertIn("could not complete", text)
        self.assertNotIn("db down", text)
        self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        self.assertEqual(self.run_tool(return_value=BOOKED, send_error=OSError("offline"))[2], BOOKED)


class CancelBookingToolTest(unittest.TestCase):
    def run_tool(self, send_error=None, **cancel):
        """Run the webhook; return the WhatsApp text and the saved tool result."""
        store = {}
        block = SimpleNamespace(type="tool_use", id="t1", name="cancel_booking", input={"booking_id": "9F2C41AB"})
        with patch.object(tasks, "get_data", lambda s: store.get(s, {})), \
                patch.object(tasks, "set_data", store.__setitem__), \
                patch.object(tasks, "deepseek_client") as client, \
                patch.object(tasks, "cancel_booking", **cancel) as cancel_booking, \
                patch.object(tasks, "send_whatsapp_message", side_effect=send_error) as send, \
                patch.object(tasks.process_ai_message, "delay"):
            client.messages.create.return_value = SimpleNamespace(content=[block])
            tasks.process_webhook.run(PAYLOAD)
        cancel_booking.assert_called_once_with("9F2C41AB")
        send.assert_called_once()
        saved = json.loads(store["123"]["messages"][-1]["content"][0]["content"])
        return send.call_args.args[0]["text"]["body"], saved

    def test_cancelled(self):
        text, saved = self.run_tool(return_value=BOOKED["booking_data"])
        self.assertIn("has been cancelled", text)
        self.assertIn("9F2C41AB", text)
        self.assertEqual(saved, BOOKED)

    def test_not_found(self):
        text, saved = self.run_tool(return_value=None)
        self.assertIn("could not find", text)
        self.assertFalse(saved["success"])

    def test_crash_still_replies(self):
        text, saved = self.run_tool(side_effect=RuntimeError("db down"))
        self.assertIn("could not cancel", text)
        self.assertNotIn("db down", text)
        self.assertFalse(saved["success"])

    def test_failed_send_keeps_tool_result(self):
        self.assertEqual(self.run_tool(return_value=BOOKED["booking_data"], send_error=OSError("offline"))[1], BOOKED)


if __name__ == "__main__":
    unittest.main()
