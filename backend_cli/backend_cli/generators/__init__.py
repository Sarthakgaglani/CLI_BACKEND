from abc import ABC, abstractmethod
from typing import List


class BaseGenerator(ABC):
    def __init__(self, project_name: str, apps: List[str]):
        self.project_name = project_name
        self.apps = apps

    @abstractmethod
    def generate(self) -> None:
        pass
