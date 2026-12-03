import logging
import os
import signal
import socket
import threading
import time

from sqlalchemy import inspect

from app.database import engine
from app.services.data_retention import run_retention_cleanup
from app.services.notification_outbox import process_due_deliveries
from app.services.worker_heartbeat import record_worker_heartbeat

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("govconnectx.notification_worker")

STOP_EVENT = threading.Event()
REQUIRED_TABLES = {"notification_deliveries", "phone_verifications", "notification_worker_heartbeats"}


def install_signal_handlers(stop_event=STOP_EVENT):
    """Ask the worker to finish its current cycle and stop on SIGTERM/SIGINT."""
    def request_shutdown(signum, _frame):
        logger.info("Received signal %s; stopping after the current delivery cycle", signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)


def wait_for_schema(stop_event=STOP_EVENT, retry_seconds=5):
    """Wait until API migrations are visible, but remain interruptible."""
    while not stop_event.is_set():
        try:
            available_tables = set(inspect(engine).get_table_names())
            if REQUIRED_TABLES.issubset(available_tables):
                return True
        except Exception:
            logger.exception("Could not check notification worker database readiness")

        logger.info("Waiting for API database migrations before starting notification worker")
        if stop_event.wait(max(0.1, retry_seconds)):
            break

    return False


def _read_int_setting(name, default, minimum, maximum=None):
    raw_value = os.getenv(name, str(default))
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        logger.warning("Invalid %s=%r; using default %s", name, raw_value, default)
        value = default

    value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def main(stop_event=None, install_signals=True):
    stop_event = stop_event or STOP_EVENT
    if install_signals:
        try:
            install_signal_handlers(stop_event)
        except ValueError:
            # signal.signal is only available from the main interpreter thread.
            logger.warning("Signal handlers were not installed outside the main thread")

    if not wait_for_schema(stop_event):
        logger.info("Notification worker stopped before the database became ready")
        return

    poll_seconds = _read_int_setting("NOTIFICATION_WORKER_POLL_SECONDS", 15, 5, 3600)
    batch_size = _read_int_setting("NOTIFICATION_WORKER_BATCH_SIZE", 25, 1, 100)
    worker_id = (os.getenv("NOTIFICATION_WORKER_ID") or f"{socket.gethostname()}:{os.getpid()}")[:120]
    logger.info(
        "GovConnectX notification worker started (id=%s, poll=%ss, batch=%s)",
        worker_id,
        poll_seconds,
        batch_size,
    )
    record_worker_heartbeat(worker_id, status="running")

    last_cleanup = time.monotonic() - 86400
    while not stop_event.is_set():
        try:
            if time.monotonic() - last_cleanup >= 86400:
                counts = run_retention_cleanup()
                logger.info("Retention cleanup completed: %s", counts)
                last_cleanup = time.monotonic()

            processed = process_due_deliveries(
                batch_size=batch_size,
                heartbeat_callback=lambda: record_worker_heartbeat(worker_id, status="running"),
            )
            if processed:
                logger.info("Processed %s notification deliveries", processed)
            record_worker_heartbeat(worker_id, status="running")
        except Exception:
            logger.exception("Notification worker cycle failed")
            record_worker_heartbeat(
                worker_id,
                status="error",
                last_error="Notification worker cycle failed",
            )

        # Event.wait allows SIGTERM/SIGINT to interrupt the idle period.
        stop_event.wait(poll_seconds)

    logger.info("GovConnectX notification worker stopped cleanly")


if __name__ == "__main__":
    main()
