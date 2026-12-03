import signal
import threading
import unittest
from unittest.mock import patch, ANY

from app.workers import notification_worker


class NotificationWorkerTests(unittest.TestCase):
    def test_wait_for_schema_returns_when_required_tables_exist(self):
        stop_event = threading.Event()
        with patch.object(notification_worker, "inspect") as inspect_database:
            inspect_database.return_value.get_table_names.return_value = {
                "notification_deliveries",
                "phone_verifications",
                "notification_worker_heartbeats",
                "users",
            }
            self.assertTrue(notification_worker.wait_for_schema(stop_event, retry_seconds=0.1))

    def test_wait_for_schema_can_be_cancelled_before_database_is_ready(self):
        stop_event = threading.Event()
        stop_event.set()
        with patch.object(notification_worker, "inspect") as inspect_database:
            self.assertFalse(notification_worker.wait_for_schema(stop_event))
            inspect_database.assert_not_called()

    def test_signal_handler_requests_clean_shutdown(self):
        stop_event = threading.Event()
        with patch.object(notification_worker.signal, "signal") as register:
            notification_worker.install_signal_handlers(stop_event)
            handlers = [call.args[1] for call in register.call_args_list]
            self.assertEqual(len(handlers), 2)
            handlers[0](signal.SIGTERM, None)
        self.assertTrue(stop_event.is_set())

    def test_main_finishes_current_cycle_then_stops(self):
        stop_event = threading.Event()

        def process_one_cycle(batch_size, heartbeat_callback=None):
            self.assertEqual(batch_size, 25)
            self.assertTrue(callable(heartbeat_callback))
            heartbeat_callback()
            stop_event.set()
            return 2

        with (
            patch.object(notification_worker, "wait_for_schema", return_value=True),
            patch.object(notification_worker, "run_retention_cleanup", return_value={"deleted": 0}),
            patch.object(notification_worker, "process_due_deliveries", side_effect=process_one_cycle) as process,
            patch.object(notification_worker, "record_worker_heartbeat") as heartbeat,
            patch.dict(
                "os.environ",
                {
                    "NOTIFICATION_WORKER_POLL_SECONDS": "15",
                    "NOTIFICATION_WORKER_BATCH_SIZE": "25",
                    "NOTIFICATION_WORKER_ID": "test-worker",
                },
            ),
        ):
            notification_worker.main(stop_event=stop_event, install_signals=False)

        process.assert_called_once_with(batch_size=25, heartbeat_callback=ANY)
        self.assertGreaterEqual(heartbeat.call_count, 3)
        heartbeat.assert_any_call("test-worker", status="running")

    def test_invalid_worker_settings_fall_back_to_safe_defaults(self):
        with patch.dict(
            "os.environ",
            {
                "NOTIFICATION_WORKER_POLL_SECONDS": "not-a-number",
                "NOTIFICATION_WORKER_BATCH_SIZE": "999",
            },
        ):
            self.assertEqual(
                notification_worker._read_int_setting("NOTIFICATION_WORKER_POLL_SECONDS", 15, 5, 3600),
                15,
            )
            self.assertEqual(
                notification_worker._read_int_setting("NOTIFICATION_WORKER_BATCH_SIZE", 25, 1, 100),
                100,
            )


if __name__ == "__main__":
    unittest.main()
