class RuleValidationError(ValueError):
    """A deterministic rule validation error safe to return to an administrator."""

    def __init__(self, code: str, message: str, field: str = "rule") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "field": self.field}
