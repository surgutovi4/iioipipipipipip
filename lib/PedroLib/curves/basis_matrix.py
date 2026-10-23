from typing import Dict, List
from ..math.matrix import Matrix


class BasisMatrixSupplier:
    """
    Генератор характеристических матриц для полиномов Безье произвольного порядка
    на основе треугольника Паскаля со знакопеременными коэффициентами.
    Кэширует результаты для ускорения работы.
    Полная эквивалентность com.pedropathing.paths.curves.bezier.BasisMatrixSupplier.
    """

    _cache: Dict[int, Matrix] = {}
    _initialized: bool = False

    @classmethod
    def initialize(cls) -> None:
        """
        Предварительно кэширует характеристические матрицы 2, 3, 4 и 5 порядков.
        """
        if not cls._initialized:
            cls.get_bezier_characteristic_matrix(2)
            cls.get_bezier_characteristic_matrix(3)
            cls.get_bezier_characteristic_matrix(4)
            cls.get_bezier_characteristic_matrix(5)
            cls._initialized = True

    @staticmethod
    def _generate_pascal_triangle(layers: int) -> List[List[float]]:
        output = [[0.0] * layers for _ in range(layers)]
        output[0][0] = 1.0

        for row in range(1, layers):
            a = 0.0
            for col in range(row + 1):
                b = output[row - 1][col]
                # Правило со знакопеременными знаками: b - a
                output[row][col] = b - a
                a = b

        return output

    @staticmethod
    def generate_bezier_characteristic_matrix(control_point_count: int) -> Matrix:
        """
        Генерирует характеристическую матрицу Безье размера N x N.
        2 - квадратичная, 3 - кубическая, 4 - 4-й порядок, 5 - квинтика и т.д.
        """
        output_vals = BasisMatrixSupplier._generate_pascal_triangle(control_point_count)
        sampled_row = list(output_vals[-1])

        for i in range(1, control_point_count):
            for j in range(i + 1):
                output_vals[i][j] *= sampled_row[i]

        return Matrix(output_vals)

    @classmethod
    def get_bezier_characteristic_matrix(cls, control_point_count: int) -> Matrix:
        """Возвращает кэшированную характеристическую матрицу Безье."""
        if control_point_count not in cls._cache:
            cls._cache[control_point_count] = cls.generate_bezier_characteristic_matrix(control_point_count)
        return cls._cache[control_point_count]

    # CamelCase aliases
    generateBezierCharacteristicMatrix = generate_bezier_characteristic_matrix
    getBezierCharacteristicMatrix = get_bezier_characteristic_matrix
