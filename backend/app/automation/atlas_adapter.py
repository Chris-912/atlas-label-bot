from abc import ABC, abstractmethod


class AtlasAdapter(ABC):
    """Isolated browser automation interface for Atlas UI interaction."""

    @abstractmethod
    def open_task(self, task_id: str) -> None:
        ...

    @abstractmethod
    def locate_segment(self, segment_identifier: str) -> None:
        ...

    @abstractmethod
    def read_task_state(self) -> dict:
        ...

    @abstractmethod
    def locate_label_field(self) -> None:
        ...

    @abstractmethod
    def enter_label(self, label: str) -> None:
        ...

    @abstractmethod
    def verify_entered_label(self, label: str) -> bool:
        ...

    @abstractmethod
    def submit_if_permitted(self) -> None:
        ...

    @abstractmethod
    def move_to_next_task(self) -> None:
        ...


class MockAtlasAdapter(AtlasAdapter):
    """Mock adapter for local testing without real Atlas access."""

    def __init__(self) -> None:
        self.state: dict = {"label_field": "", "task_id": None}

    def open_task(self, task_id: str) -> None:
        self.state["task_id"] = task_id

    def locate_segment(self, segment_identifier: str) -> None:
        self.state["segment"] = segment_identifier

    def read_task_state(self) -> dict:
        return dict(self.state)

    def locate_label_field(self) -> None:
        self.state["label_field_ready"] = True

    def enter_label(self, label: str) -> None:
        self.state["label_field"] = label

    def verify_entered_label(self, label: str) -> bool:
        return self.state.get("label_field") == label

    def submit_if_permitted(self) -> None:
        self.state["submitted"] = False

    def move_to_next_task(self) -> None:
        self.state["task_id"] = None
