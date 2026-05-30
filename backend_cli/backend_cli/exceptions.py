class BackendCLIError(Exception):
    pass


class ValidationError(BackendCLIError):
    pass


class GeneratorError(BackendCLIError):
    pass
