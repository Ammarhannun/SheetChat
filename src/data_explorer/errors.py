class ExplorerError(Exception):
    """An actionable error that can be displayed without a traceback."""


class DataError(ExplorerError):
    pass


class PlanError(ExplorerError):
    pass


class PlannerError(ExplorerError):
    pass


class StorageError(ExplorerError):
    pass
