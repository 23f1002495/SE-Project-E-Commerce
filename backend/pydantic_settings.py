import os
from typing import Any, Dict

from pydantic import FieldInfo, AliasChoices

SettingsConfigDict = dict

class BaseSettings:
    """Minimal replacement for pydantic-settings.BaseSettings.

    It reads environment variables for annotated fields and applies simple casting.
    """
    def __init__(self, **kwargs):
        annotations = getattr(self.__class__, "__annotations__", {})
        for name, ann in annotations.items():
            # class-level default
            default = getattr(self.__class__, name, None)
            value = None

            env_names = []
            if isinstance(default, FieldInfo):
                # Prefer explicit env name
                if default.env:
                    env_names.append(default.env)
                # validation_alias may be AliasChoices
                if default.validation_alias:
                    if isinstance(default.validation_alias, AliasChoices):
                        env_names.extend(list(default.validation_alias))
                    elif isinstance(default.validation_alias, (list, tuple)):
                        env_names.extend(list(default.validation_alias))
                # fallback to upper-case field name
            env_names.append(name.upper())

            # Look up in provided kwargs (allow overrides) first
            if name in kwargs:
                value = kwargs[name]
            else:
                for e in env_names:
                    v = os.getenv(e)
                    if v is not None:
                        value = v
                        break

            # If still None, use the default from FieldInfo or class default
            if value is None:
                if isinstance(default, FieldInfo):
                    if default.default is not ...:
                        value = default.default
                    else:
                        # required field without env; leave as None
                        value = None
                else:
                    # If class default is provided (not FieldInfo), use it
                    if default is not None:
                        value = default
                    else:
                        value = None

            # Cast simple types
            if value is not None:
                try:
                    if ann is int:
                        value = int(value)
                    elif ann is float:
                        value = float(value)
                    elif ann is bool:
                        if isinstance(value, str):
                            value = value.lower() in ("1", "true", "yes", "on")
                        else:
                            value = bool(value)
                    else:
                        # leave as string or supplied type
                        pass
                except Exception:
                    pass

            setattr(self, name, value)

    def dict(self) -> Dict[str, Any]:
        annotations = getattr(self.__class__, "__annotations__", {})
        return {name: getattr(self, name, None) for name in annotations}
