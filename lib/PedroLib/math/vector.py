from __future__ import annotations
import math
from typing import List, Sequence, Union, TYPE_CHECKING

if TYPE_CHECKING:
    from .matrix import Matrix
    from .vector2d import Vector2D


class CallableList(list):
    def __call__(self) -> list:
        return self


class Vector:
    """
    Универсальный n-мерный математический вектор (аналог Vector.java из PedroPathing).
    Поддерживает преобразования матрицами, проекции, ортогонализацию Грама-Шмидта,
    векторные и тензорные произведения.
    """

    __slots__ = ("_elements",)

    def __init__(self, *elements: Union[float, Sequence[float]]):
        if len(elements) == 1 and isinstance(elements[0], (list, tuple)):
            self._elements = [float(x) for x in elements[0]]
        else:
            self._elements = [float(x) for x in elements]

    @property
    def elements(self) -> List[float]:
        return CallableList(self._elements)

    def size(self) -> int:
        return len(self._elements)

    def __len__(self) -> int:
        return len(self._elements)

    def get(self, i: int) -> float:
        return self._elements[i]

    def __getitem__(self, i: int) -> float:
        return self._elements[i]

    def magnitude_squared(self) -> float:
        return sum(x * x for x in self._elements)

    def magnitude(self) -> float:
        return math.sqrt(self.magnitude_squared())

    def normalized(self) -> Vector:
        mag = self.magnitude()
        if mag < 1e-9:
            raise ValueError("Невозможно нормализовать нулевой вектор (magnitude < 1e-9).")
        return self.div(mag)

    def times(self, scalar: float) -> Vector:
        return Vector(*(x * scalar for x in self._elements))

    def div(self, scalar: float) -> Vector:
        if scalar == 0:
            raise ZeroDivisionError("Деление вектора на ноль.")
        return Vector(*(x / scalar for x in self._elements))

    def plus(self, other: Vector) -> Vector:
        if len(self) != len(other):
            raise ValueError(f"Размерности векторов не совпадают: {len(self)} != {len(other)}")
        return Vector(*(a + b for a, b in zip(self._elements, other._elements)))

    def minus(self, other: Vector) -> Vector:
        if len(self) != len(other):
            raise ValueError(f"Размерности векторов не совпадают: {len(self)} != {len(other)}")
        return Vector(*(a - b for a, b in zip(self._elements, other._elements)))

    def dot(self, other: Vector) -> float:
        if len(self) != len(other):
            raise ValueError(f"Размерности векторов не совпадают: {len(self)} != {len(other)}")
        return sum(a * b for a, b in zip(self._elements, other._elements))

    def hadamard(self, other: Vector) -> Vector:
        if len(self) != len(other):
            raise ValueError(f"Размерности векторов не совпадают: {len(self)} != {len(other)}")
        return Vector(*(a * b for a, b in zip(self._elements, other._elements)))

    def transform(self, m: Matrix) -> Vector:
        """Трансформирует вектор матрицей: m * v."""
        if m.cols != len(self):
            raise ValueError(f"Размерность матрицы cols={m.cols} не совпадает с вектором len={len(self)}")
        result = []
        for i in range(m.rows):
            s = 0.0
            for j in range(m.cols):
                s += m.get(i, j) * self._elements[j]
            result.append(s)
        return Vector(result)

    def project_onto(self, other: Vector) -> Vector:
        denom = other.dot(other)
        if denom < 1e-12:
            return Vector.zero(len(self))
        return other.times(self.dot(other) / denom)

    def quadratic_form(self, m: Matrix) -> float:
        """Вычисляет v^T * m * v."""
        return self.dot(self.transform(m))

    def angle_to(self, other: Vector) -> float:
        if self.is_zero() or other.is_zero():
            raise ValueError("Невозможно вычислить угол к или от нулевого вектора.")
        cos_theta = self.dot(other) / (self.magnitude() * other.magnitude())
        cos_theta = max(-1.0, min(1.0, cos_theta))
        return math.acos(cos_theta)

    def distance(self, other: Vector) -> float:
        return self.minus(other).magnitude()

    def abs(self) -> Vector:
        return Vector(*(abs(x) for x in self._elements))

    def is_zero(self, tol: float = 1e-9) -> bool:
        return self.magnitude_squared() < (tol * tol)

    def to_matrix(self) -> Matrix:
        from .matrix import Matrix
        return Matrix([[x] for x in self._elements])

    def to_vector2d(self) -> Vector2D:
        if len(self) != 2:
            raise ValueError(f"Вектор должен содержать ровно 2 элемента (содержит {len(self)})")
        from .vector2d import Vector2D
        return Vector2D(self._elements[0], self._elements[1])

    def outer(self, other: Vector) -> Matrix:
        """Внешнее тензорное произведение v * other^T."""
        from .matrix import Matrix
        data = []
        for a in self._elements:
            row = [a * b for b in other._elements]
            data.append(row)
        return Matrix(data)

    def cross(self, other: Vector) -> Vector:
        """Векторное произведение в 3D."""
        if len(self) != 3 or len(other) != 3:
            raise ValueError("Векторное произведение реализовано только для 3D векторов")
        return Vector(
            self._elements[1] * other._elements[2] - self._elements[2] * other._elements[1],
            self._elements[2] * other._elements[0] - self._elements[0] * other._elements[2],
            self._elements[0] * other._elements[1] - self._elements[1] * other._elements[0],
        )

    @classmethod
    def zero(cls, dim: int) -> Vector:
        return cls([0.0] * dim)

    @classmethod
    def e(cls, i: int, dim: int) -> Vector:
        data = [0.0] * dim
        data[i] = 1.0
        return cls(data)

    @staticmethod
    def gram_schmidt(*vectors: Vector) -> List[Vector]:
        """Ортогонализация Грама-Шмидта."""
        k = len(vectors)
        result = [Vector(v.elements) for v in vectors]
        for i in range(k):
            norm = result[i].magnitude()
            if norm < 1e-10:
                raise ValueError("Векторы линейно зависимы (нулевой вектор в Граме-Шмидте)")
            result[i] = result[i].normalized()
            for j in range(i + 1, k):
                comp = result[i].dot(result[j])
                result[j] = result[j].minus(result[i].times(comp))
        return result

    # Operators
    def __add__(self, other: Vector) -> Vector:
        return self.plus(other)

    def __sub__(self, other: Vector) -> Vector:
        return self.minus(other)

    def __mul__(self, scalar: Union[int, float]) -> Vector:
        return self.times(float(scalar))

    def __rmul__(self, scalar: Union[int, float]) -> Vector:
        return self.times(float(scalar))

    def __truediv__(self, scalar: Union[int, float]) -> Vector:
        return self.div(float(scalar))

    def __neg__(self) -> Vector:
        return self.times(-1.0)

    def __repr__(self) -> str:
        return f"Vector({self._elements})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Vector):
            return len(self) == len(other) and all(abs(a - b) < 1e-9 for a, b in zip(self._elements, other._elements))
        return False

    # CamelCase aliases
    magnitudeSquared = magnitude_squared
    projectOnto = project_onto
    quadraticForm = quadratic_form
    angleTo = angle_to
    toMatrix = to_matrix
    toVector2D = to_vector2d
    gramSchmidt = staticmethod(gram_schmidt)
