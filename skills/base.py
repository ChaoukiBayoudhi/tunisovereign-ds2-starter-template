from abc import ABC, abstractmethod


class BaseAgentSkill(ABC):
    """Classe de base de toutes les Skills de l'agent."""

    name: str = "base_skill"

    @abstractmethod
    def run(self, data: dict) -> dict:
        """Reçoit un dict, renvoie un dict."""
        raise NotImplementedError