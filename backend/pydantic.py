from typing import Iterable, Any

class AliasChoices:
    def __init__(self, *choices: str):
        self.choices = []
        # Allow passing an iterable
        if len(choices) == 1 and isinstance(choices[0], (list, tuple)):
            self.choices = list(choices[0])
        else:
            self.choices = list(choices)

    def __iter__(self) -> Iterable[str]:
        return iter(self.choices)


class FieldInfo:
    def __init__(self, default: Any = ..., **kwargs):
        self.default = default
        # common kwargs used by the project
        self.env = kwargs.get("env")
        self.validation_alias = kwargs.get("validation_alias")
        self.metadata = {k: v for k, v in kwargs.items()}


def Field(default: Any = ..., **kwargs) -> FieldInfo:
    return FieldInfo(default, **kwargs)
