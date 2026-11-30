class SeatFlowError(Exception):
    """Base domain error."""


class NotFoundError(SeatFlowError):
    pass


class ForbiddenError(SeatFlowError):
    pass


class InsufficientInventoryError(SeatFlowError):
    def __init__(self, available: int, requested: int):
        self.available = available
        self.requested = requested
        super().__init__(
            f"Insufficient inventory: available={available}, requested={requested}"
        )


class InvalidTransitionError(SeatFlowError):
    pass


class IdempotencyConflictError(SeatFlowError):
    def __init__(self):
        super().__init__("Idempotency key already used with a different request")
