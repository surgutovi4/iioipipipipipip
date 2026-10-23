from typing import List, Sequence, Union
from ..math.matrix import Matrix


def falling_factorial(i: int, diff_level: int) -> float:
    """
    Коэффициент убывающего факториала для производных:
    i * (i - 1) * ... * (i - diff_level + 1), i! / (i - diff_level)!, или 0 если i < diff_level.
    """
    if i < diff_level:
        return 0.0
    result = 1.0
    for k in range(diff_level):
        result *= (i - k)
    return float(result)


class PolynomialMatrix:
    """
    Формирует вектор-строку степеней параметра t: [1, t, t^2, ..., t^(n-1)]
    и их производных любого порядка (diff_level).
    Полная эквивалентность com.pedropathing.paths.curves.bezier.PolynomialMatrix.
    """

    def __init__(self, control_point_count: int):
        self._control_point_count = control_point_count

    @property
    def control_point_count(self) -> int:
        return self._control_point_count

    def get_control_point_count(self) -> int:
        return self._control_point_count

    def get_t_matrix(self, diff_level: Union[int, Sequence[int]], t: Union[float, Sequence[float]]) -> Matrix:
        """
        Перегрузка для:
        1. diff_level: int, t: float -> матрица 1 x N
        2. diff_level: int, t: Sequence[float] -> матрица M x N
        3. diff_level: Sequence[int], t: float -> матрица K x N
        """
        if isinstance(diff_level, (list, tuple)):
            # diff_level is an array of levels at a single t: float
            t_val = float(t) if not isinstance(t, (list, tuple)) else float(t[0])
            t_input = [1.0] * self._control_point_count
            for i in range(1, self._control_point_count):
                t_input[i] = t_input[i - 1] * t_val

            output = [[0.0] * self._control_point_count for _ in range(len(diff_level))]
            for diff_idx, d in enumerate(diff_level):
                for i in range(d, self._control_point_count):
                    output[diff_idx][i] = falling_factorial(i, d) * t_input[i - d]
            return Matrix(output)

        elif isinstance(t, (list, tuple)):
            # diff_level is int, t is sequence of floats
            t_vals = list(t)
            output = [[0.0] * self._control_point_count for _ in range(len(t_vals))]
            t_input = [1.0] * len(t_vals)
            for i in range(diff_level, self._control_point_count):
                coeff = falling_factorial(i, diff_level)
                for j in range(len(t_vals)):
                    output[j][i] = t_input[j] * coeff
                    t_input[j] *= t_vals[j]
            return Matrix(output)

        else:
            # diff_level is int, t is float
            t_val = float(t)
            output = [0.0] * self._control_point_count
            t_input = 1.0
            for i in range(diff_level, self._control_point_count):
                output[i] = t_input * falling_factorial(i, diff_level)
                t_input *= t_val
            return Matrix([output])

    def get_t_matrix_batch(self, diff_level: int, t_values: Sequence[float]) -> Matrix:
        return self.get_t_matrix(diff_level, t_values)

    # CamelCase aliases
    getControlPointCount = get_control_point_count
    getTMatrix = get_t_matrix
