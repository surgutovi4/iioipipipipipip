from __future__ import annotations
import math
from typing import List, Sequence, Tuple, Union
from .pair import Pair


def solve_quadratic(a: float, b: float, c: float) -> Pair[float, float]:
    """
    Численно устойчивое решение квадратного уравнения a*x^2 + b*x + c = 0
    по формуле Мюллера/Цитараука (предотвращает потерю точности при вычитании близких чисел).
    """
    if abs(a) < 1e-12:
        if abs(b) < 1e-12:
            return Pair(0.0, 0.0)
        root = -c / b
        return Pair(root, root)

    discrim = b * b - 4.0 * a * c
    if discrim < 0:
        return Pair(0.0, 0.0)

    sqrt_d = math.sqrt(discrim)
    q = -0.5 * (b + math.copysign(sqrt_d, b))
    if abs(q) < 1e-12:
        return Pair(0.0, 0.0)

    r1 = q / a
    r2 = c / q
    return Pair(r1, r2)


def clamp(val: float, min_val: float, max_val: float) -> float:
    """Ограничивает значение диапазоном [min_val, max_val]."""
    return max(min_val, min(max_val, val))


def signum(val: float) -> float:
    """Возвращает знак числа (-1.0, 0.0, 1.0)."""
    if val > 0:
        return 1.0
    elif val < 0:
        return -1.0
    return 0.0


def binomial(n: int, k: int) -> float:
    """Биномиальный коэффициент C(n, k)."""
    if k < 0 or k > n:
        return 0.0
    if k == 0 or k == n:
        return 1.0
    k = min(k, n - k)
    result = 1.0
    for i in range(1, k + 1):
        result = result * (n - (k - i)) / i
    return float(result)


def lerp(a: float, b: float, t: float) -> float:
    """Линейная интерполяция между a и b при параметре t."""
    return (1.0 - t) * a + t * b


def linspace(start: float, end: float, count: int) -> List[float]:
    """Генерирует count равномерно распределенных точек от start до end."""
    if count < 2:
        raise ValueError("Samples must be >= 2")
    step = (end - start) / (count - 1)
    return [start + i * step for i in range(count)]


def is_approx_equal(a: float, b: float, tol: float = 1e-6) -> bool:
    """Проверяет приблизительное равенство двух чисел с заданной точностью."""
    return abs(a - b) <= tol


def linear_fit(x: Sequence[float], y: Sequence[float]) -> Tuple[float, float]:
    """
    Линейная регрессия методом наименьших квадратов: y = m*x + b.
    Возвращает (intercept, slope) -> [b, m].
    """
    n = len(x)
    if n != len(y) or n < 2:
        raise ValueError("Массивы x и y должны иметь одинаковую длину >= 2")
    sum_x = sum(x)
    sum_y = sum(y)
    sum_xy = sum(xi * yi for xi, yi in zip(x, y))
    sum_x2 = sum(xi * xi for xi in x)

    denom = n * sum_x2 - sum_x * sum_x
    if abs(denom) < 1e-12:
        raise ValueError("Невозможно выполнить линейную регрессию: вертикальная прямая")

    m = (n * sum_xy - sum_x * sum_y) / denom
    b = (sum_y - m * sum_x) / n
    return (b, m)


def quadratic_fit(samples: Sequence[Sequence[float]]) -> Tuple[float, float]:
    """
    Квадратичная аппроксимация (для тормозных моделей d = b*v + a*v^2).
    samples: список пар [v, d].
    Возвращает (b, a) -> линейный и квадратичный коэффициенты.
    """
    s11 = 0.0
    s12 = 0.0
    s22 = 0.0
    t1 = 0.0
    t2 = 0.0

    for sample in samples:
        x1 = sample[0]
        d = sample[1]
        x2 = x1 * x1

        s11 += x1 * x1
        s12 += x1 * x2
        s22 += x2 * x2
        t1 += x1 * d
        t2 += x2 * d

    det = s11 * s22 - s12 * s12
    if abs(det) < 1e-12:
        raise ValueError("Матрица регрессии сингулярна")

    b = (t1 * s22 - t2 * s12) / det
    a = (s11 * t2 - s12 * t1) / det
    return (b, a)


class Utils:
    """Статический класс утилит (Utils.java)."""

    solveQuadratic = staticmethod(solve_quadratic)
    clamp = staticmethod(clamp)
    binomial = staticmethod(binomial)
    lerp = staticmethod(lerp)
    linspace = staticmethod(linspace)
    linearFit = staticmethod(linear_fit)
    quadraticFit = staticmethod(quadratic_fit)
    isApproxEqual = staticmethod(is_approx_equal)
    signum = staticmethod(signum)
