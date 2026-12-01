import json
from datetime import datetime
from typing import Optional

from utils.validation_utils import is_valid_count, is_valid_datetime, is_valid_id, is_valid_uuid


class SentReport:

    # region ERRORS
    NonValidId = "SentReport.NonValidId"
    NonValidToken = "SentReport.NonValidToken"
    NonValidStatus = "SentReport.NonValidStatus"
    NonValidSamplesAfter = "SentReport.NonValidSamplesAfter"
    NonValidLastReportEnd = "SentReport.NonValidLastReportEnd"
    NonValidSampleCount = "SentReport.NonValidSampleCount"
    # endregion

    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    STATUSES = (PENDING, SUCCESS, FAILED)

    # region CONSTRUCTOR
    def __init__(
        self,
        token: str,
        status: str = PENDING,
        samples_after: Optional[datetime] = None,
        last_report_end: Optional[datetime] = None,
        sample_count: int = 0,
        reason: Optional[str] = None,
        client_ip: Optional[str] = None,
        id: Optional[int] = None,
    ) -> None:
        """One report request. token = the client's request UUID (stored as last_report_uuid)."""
        self.id = id
        self.token = token
        self.status = status
        self.samples_after = samples_after
        self.last_report_end = last_report_end
        self.sample_count = sample_count
        self.reason = reason
        self.client_ip = client_ip
    # endregion

    # region PROPERTIES
    @property
    def id(self) -> Optional[int]:
        return self._id

    @id.setter
    def id(self, value: Optional[int]) -> None:
        if not is_valid_id(value):
            raise ValueError(SentReport.NonValidId)
        self._id = value

    @property
    def token(self) -> str:
        """The client's request UUID."""
        return self._token

    @token.setter
    def token(self, value: str) -> None:
        if not is_valid_uuid(value):
            raise ValueError(SentReport.NonValidToken)
        self._token = str(value)

    @property
    def status(self) -> str:
        return self._status

    @status.setter
    def status(self, value: str) -> None:
        if value not in SentReport.STATUSES:
            raise ValueError(SentReport.NonValidStatus)
        self._status = value

    @property
    def samples_after(self) -> Optional[datetime]:
        """The report holds the samples whose End is after this (None = all)."""
        return self._samples_after

    @samples_after.setter
    def samples_after(self, value: Optional[datetime]) -> None:
        if not is_valid_datetime(value):
            raise ValueError(SentReport.NonValidSamplesAfter)
        self._samples_after = value

    @property
    def last_report_end(self) -> Optional[datetime]:
        """Newest End in the report (None = no samples)."""
        return self._last_report_end

    @last_report_end.setter
    def last_report_end(self, value: Optional[datetime]) -> None:
        if not is_valid_datetime(value):
            raise ValueError(SentReport.NonValidLastReportEnd)
        self._last_report_end = value

    @property
    def sample_count(self) -> int:
        return self._sample_count

    @sample_count.setter
    def sample_count(self, value: int) -> None:
        if not is_valid_count(value):
            raise ValueError(SentReport.NonValidSampleCount)
        self._sample_count = value
    # endregion

    # region UTILS
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "token": self.token,
            "status": self.status,
            "samples_after": self.samples_after.isoformat() if self.samples_after else None,
            "last_report_end": self.last_report_end.isoformat() if self.last_report_end else None,
            "sample_count": self.sample_count,
            "reason": self.reason,
            "client_ip": self.client_ip,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    def __repr__(self) -> str:
        return (
            f"SentReport(id={self.id!r}, token={self.token!r}, status={self.status!r}, "
            f"samples_after={self.samples_after!r}, last_report_end={self.last_report_end!r}, "
            f"sample_count={self.sample_count!r})"
        )
    # endregion
