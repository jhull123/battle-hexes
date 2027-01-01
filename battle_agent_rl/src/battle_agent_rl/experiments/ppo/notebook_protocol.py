"""Save and verify a notebook comparison's predeclared protocol."""

from .store import read_json, write_once


class NotebookProtocol:
    def __init__(self, root, design):
        self.path = root / "experiment.json"
        self.record = design.protocol()

    def verify(self, *, has_evidence):
        if self.path.is_symlink():
            raise ValueError(f"Unexpected experiment plan link: {self.path}")
        if not self.path.exists():
            if has_evidence:
                raise ValueError(f"Missing experiment protocol: {self.path}")
            return False
        try:
            record = read_json(self.path)
            if not isinstance(record, dict):
                raise ValueError("Expected a notebook experiment record")
            version = record.pop("version")
            if type(version) is not int or version not in (1, 2, 3):
                raise ValueError("Unsupported notebook experiment version")
            if version in (1, 2):
                record.pop("runtime", None)
            if record != self.record:
                raise ValueError("Saved experiment protocol differs")
            return True
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{self.path}: {error}") from error

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            write_once(self.path, dict(self.record, version=3))
        except FileExistsError:
            self.verify(has_evidence=True)
