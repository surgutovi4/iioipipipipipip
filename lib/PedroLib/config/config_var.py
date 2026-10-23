from __future__ import annotations
from typing import TypeVar, Generic, List, Optional, Callable, Any
from .validator import Validator
from .modifier import Modifier

T = TypeVar("T")


class ConfigVar(Generic[T]):
    """
    Реактивная конфигурационная переменная с валидацией, поддержкой значений по умолчанию
    и временными модификаторами `at(temp_value)` для сегментов траектории.
    """

    def __init__(
        self,
        value: Optional[T] = None,
        validators: Optional[List[Validator[T]]] = None,
        has_value: Optional[bool] = None,
    ):
        self._validators: List[Validator[T]] = list(validators) if validators else []
        self._value: Optional[T] = value
        self._has_value: bool = (value is not None) if has_value is None else has_value
        if self._has_value and self._value is not None:
            self._validate(self._value)

    @classmethod
    def required(cls, *validators: Validator[T]) -> ConfigVar[T]:
        """Создает обязательную переменную, которая должна быть установлена до чтения."""
        val_list = list(validators)
        val_list.append(Validator.nonnull())
        return cls(value=None, validators=val_list, has_value=False)

    @classmethod
    def required_nullable(cls, *validators: Validator[T]) -> ConfigVar[T]:
        """Создает обязательную переменную (может быть None, если проходит валидаторы)."""
        return cls(value=None, validators=list(validators), has_value=False)

    @classmethod
    def of(cls, default_value: T, *validators: Validator[T]) -> ConfigVar[T]:
        """Создает переменную со значением по умолчанию и валидатором nonnull."""
        val_list = list(validators)
        val_list.append(Validator.nonnull())
        return cls(value=default_value, validators=val_list, has_value=True)

    @classmethod
    def of_nullable(cls, default_value: Optional[T], *validators: Validator[T]) -> ConfigVar[T]:
        """Создает переменную со значением по умолчанию (допускается None)."""
        return cls(value=default_value, validators=list(validators), has_value=True)

    def get(self) -> T:
        """Возвращает текущее значение переменной."""
        if not self._has_value:
            raise ValueError("Конфигурационная переменная не инициализирована (значение не установлено)!")
        self._validate(self._value)
        return self._value  # type: ignore

    def set(self, new_value: T) -> None:
        """Устанавливает новое значение с предварительной валидацией."""
        self._validate(new_value)
        self._value = new_value
        self._has_value = True

    def at(self, temp_value: T) -> Modifier:
        """
        Возвращает Modifier, который временно устанавливает temp_value,
        а затем восстанавливает прежнее значение.
        """
        self._validate(temp_value)
        config_var = self

        class _TempModifier(Modifier):
            def __init__(self):
                self._original_val: Optional[T] = None
                self._had_val: bool = False

            def apply(self) -> None:
                self._had_val = config_var._has_value
                self._original_val = config_var._value
                config_var._value = temp_value
                config_var._has_value = True

            def revert(self) -> None:
                config_var._value = self._original_val
                config_var._has_value = self._had_val

        return _TempModifier()

    def _validate(self, val: Any) -> None:
        for validator in self._validators:
            if not validator.validate(val):
                raise ValueError(f"Недопустимое значение для переменной конфигурации: {val!r} (не пройдена валидация)")

    def __call__(self) -> T:
        return self.get()

    def __repr__(self) -> str:
        val_str = repr(self._value) if self._has_value else "<not set>"
        return f"ConfigVar({val_str})"
