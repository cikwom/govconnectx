from dataclasses import dataclass


@dataclass(frozen=True)
class DeliveryOutcome:
    accepted: bool
    provider_reference: str | None = None
    provider_status: str | None = None
    failure_type: str | None = None
    retryable: bool = True
    error_message: str | None = None

    def __bool__(self) -> bool:
        return self.accepted
