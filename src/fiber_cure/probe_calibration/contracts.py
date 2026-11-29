"""换温度探头后的校温依据契约。

配对读数是旧探头（参考）与新探头在同一时点同一温区的并列测量；只有交班前
确认的配对才能成为校温依据。同一探头、同一温区的炉次共用同一条依据。
"""
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Pairing:
    probe: str
    zone: str
    measured: float
    reference: float
    confirmed: datetime

    @property
    def offset(self):
        """新探头相对旧探头口径的偏差：参考读数减新探头读数。"""
        return self.reference - self.measured


@dataclass(frozen=True)
class Bias:
    probe: str
    zone: str
    bias: float
    half_width: float
    pairs: int
    trusted: bool
    reason: str | None

    @property
    def lower(self):
        return self.bias - self.half_width

    @property
    def upper(self):
        return self.bias + self.half_width


@dataclass(frozen=True)
class CalibrationHold:
    ticket: str
    zone: str
    probe: str | None
    reason: str
