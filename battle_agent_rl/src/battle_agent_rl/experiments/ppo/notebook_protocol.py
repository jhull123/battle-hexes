"""Keep a notebook comparison bound to its predeclared campaign protocol."""

from .runtime import (
    pinned_runtime_binding, require_runtime_binding, verify_runtime_record,
)
from .store import read_json, write_once


class NotebookProtocol:
    def __init__(self, root, design):
        self.path = root / "experiment.json"
        self.record = {"version": 1, **design.protocol()}

    def read(self, *, has_evidence):
        if self.path.is_symlink():
            raise ValueError(f"Unexpected experiment plan link: {self.path}")
        if not self.path.exists():
            if has_evidence:
                raise ValueError(f"Missing experiment binding: {self.path}")
            return None
        try:
            record = read_json(self.path)
            runtime = record.pop("runtime")
            if record != self.record:
                raise ValueError("Saved experiment protocol differs")
            verify_runtime_record(runtime)
            return pinned_runtime_binding(runtime)
        except (AttributeError, OSError, KeyError, TypeError,
                ValueError) as error:
            raise ValueError(f"{self.path}: {error}") from error

    def bind(self, runtime):
        verify_runtime_record(runtime)
        expected = pinned_runtime_binding(runtime)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            write_once(self.path, dict(self.record, runtime=runtime))
        except FileExistsError:
            require_runtime_binding(runtime, self.read(has_evidence=True))
        return expected
