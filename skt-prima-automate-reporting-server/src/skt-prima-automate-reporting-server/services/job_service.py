"""The one job the server does for every request: the report of the samples not delivered yet.

run():        samples after the last *successful* report -> sent_reports row (pending) -> data
on_success(): the row becomes success, so the next report starts after its last End
on_failed():  the row becomes failed, so the next report sends the same samples again
"""
import logging
from contextlib import closing
from datetime import datetime, timezone
from typing import Callable, Optional

from dao.sent_report_dao import complete_sent_report, fail_pending_reports, insert_sent_report, last_success_end
from database.connect_to_database import connect_to_database
from models.SentReport import SentReport
from services.mysql_service import fetch_samples_after, newest_end
from services.settings_service import load_identity, load_mysql_settings
from utils.progress import NULL_PROGRESS

log = logging.getLogger(__name__)


class ServerJob:
    """Base interface: TcpServer calls these on its single connection thread."""

    def run(self, token: str, client_address: str, progress=NULL_PROGRESS) -> dict:
        """Do the job for request `token`; the returned dict is sent to the client as `data`.
        Raise to send the client an error response (on_success/on_failed are then not called).
        progress.detail(...) shows what it is doing in the connection's progress bar."""
        raise NotImplementedError

    def on_success(self, token: str, data: dict) -> None:
        """The client processed `data` successfully."""

    def on_failed(self, token: str, data: dict, reason: str) -> None:
        """The client failed, or never told its result. reason: failed | no_result | invalid_result."""


class ReportJob(ServerJob):
    """The report job, backed by MySQL (samples) and SQLite (sent_reports, settings)."""

    def __init__(self, connect: Callable = connect_to_database, fetch_samples: Callable = fetch_samples_after) -> None:
        self._connect = connect
        self._fetch_samples = fetch_samples

    def recover(self) -> None:
        """At start-up: reports left pending by a crash never got a result, so they failed."""
        with closing(self._connect()) as connection:
            count = fail_pending_reports(connection, "server_restarted")
        if count:
            log.warning("PENDING_REPORTS_FAILED: %d (the server stopped before the client answered)", count)

    def run(self, token: str, client_address: str, progress=NULL_PROGRESS) -> dict:
        with closing(self._connect()) as connection:
            progress.detail("1/3 reading settings", 0, 3)
            identity = load_identity(connection)
            settings = load_mysql_settings(connection)
            samples_after: Optional[datetime] = last_success_end(connection)
            after = samples_after.isoformat(sep=" ") if samples_after else "the start"
            progress.detail(f"2/3 reading MySQL {settings.view} after {after}", 1, 3)
            samples = self._fetch_samples(settings, samples_after)
            last_end = newest_end(samples, settings.end_column)
            progress.detail(f"3/3 recording {len(samples)} samples", 2, 3)
            insert_sent_report(connection, SentReport(
                token=token,
                samples_after=samples_after,
                last_report_end=last_end,
                sample_count=len(samples),
                client_ip=client_address.rsplit(":", 1)[0],
            ))
        log.info("REPORT_CREATED: token=%s samples=%d after=%s last_end=%s",
                 token, len(samples), samples_after, last_end)
        return {
            "responded_at": datetime.now(timezone.utc).isoformat(),
            "device": identity.to_dict(),
            "report": {
                "samples_after": samples_after,
                "last_sample_end": last_end,
                "sample_count": len(samples),
                "samples": samples,
            },
        }

    def on_success(self, token: str, data: dict) -> None:
        with closing(self._connect()) as connection:
            complete_sent_report(connection, token, SentReport.SUCCESS, None)
        log.info("REPORT_SUCCESS: token=%s samples=%s", token, data["report"]["sample_count"])

    def on_failed(self, token: str, data: dict, reason: str) -> None:
        with closing(self._connect()) as connection:
            complete_sent_report(connection, token, SentReport.FAILED, reason)
        log.warning("REPORT_FAILED: token=%s reason=%s (the samples will be sent again)", token, reason)
