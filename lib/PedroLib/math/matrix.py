from __future__ import annotations
import math
from typing import List, Sequence, Union, Tuple, Optional, TYPE_CHECKING
from ..utils.pair import Pair

if TYPE_CHECKING:
    from .vector import Vector
    from .vector2d import Vector2D


class Matrix:
    """
    Математическая матрица произвольной размерности (полный аналог Matrix.java из PedroPathing).
    Поддерживает:
    - сложение, вычитание, умножение
    - транспонирование, RREF, LU-разложение (PTLU), QR-разложение, разложение Холецкого
    - вычисление определителя (determinant), миноров, обращение (invert, inverse2x2, inverse3x3)
    - решение СЛАУ (solve), обратную и прямую подстановку (backSubstitute, forwardSubstitute)
    - аффинные 2D/3D преобразования и вращения
    """

    __slots__ = ("rows", "cols", "_data")

    def __init__(self, data: Sequence[Sequence[float]]):
        self.rows = len(data)
        if self.rows == 0:
            self.cols = 0
            self._data: List[float] = []
            return

        self.cols = len(data[0])
        self._data = [0.0] * (self.rows * self.cols)
        for i in range(self.rows):
            if len(data[i]) != self.cols:
                raise ValueError(f"Строка {i} имеет длину {len(data[i])}, ожидалось {self.cols}")
            for j in range(self.cols):
                self._data[i * self.cols + j] = float(data[i][j])

    @classmethod
    def from_flat(cls, data: Sequence[float], rows: int, cols: int) -> Matrix:
        if len(data) != rows * cols:
            raise ValueError(f"Длина массива ({len(data)}) не соответствует размерности {rows}x{cols}")
        m = cls.__new__(cls)
        m.rows = rows
        m.cols = cols
        m._data = [float(x) for x in data]
        return m

    @staticmethod
    def identity(n: int) -> Matrix:
        data = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
        return Matrix(data)

    @staticmethod
    def zero(rows: int, cols: int = 0) -> Matrix:
        if cols == 0:
            cols = rows
        return Matrix([[0.0] * cols for _ in range(rows)])

    @staticmethod
    def diag(*values: Union[float, Vector, Vector2D]) -> Matrix:
        if len(values) == 1:
            val = values[0]
            if hasattr(val, "elements"):
                elems = val.elements  # type: ignore
            elif hasattr(val, "x") and hasattr(val, "y"):
                elems = [val.x, val.y]  # type: ignore
            elif isinstance(val, (list, tuple)):
                elems = list(val)
            else:
                elems = [float(val)]
        else:
            elems = []
            for v in values:
                if hasattr(v, "x") and hasattr(v, "y"):
                    elems.extend([v.x, v.y])
                elif hasattr(v, "elements"):
                    elems.extend(v.elements)
                else:
                    elems.append(float(v))

        n = len(elems)
        data = [[0.0] * n for _ in range(n)]
        for i, v in enumerate(elems):
            data[i][i] = float(v)
        return Matrix(data)

    @staticmethod
    def rotation(theta: float) -> Matrix:
        """2x2 матрица вращения."""
        c = math.cos(theta)
        s = math.sin(theta)
        return Matrix([[c, -s], [s, c]])

    @staticmethod
    def rotation_transform(theta: float) -> Matrix:
        """3x3 аффинная матрица поворота."""
        c = math.cos(theta)
        s = math.sin(theta)
        return Matrix([
            [c, -s, 0.0],
            [s,  c, 0.0],
            [0.0, 0.0, 1.0]
        ])

    @staticmethod
    def translation_transform(x: float, y: float) -> Matrix:
        """3x3 аффинная матрица параллельного переноса."""
        return Matrix([
            [1.0, 0.0, x],
            [0.0, 1.0, y],
            [0.0, 0.0, 1.0]
        ])

    @staticmethod
    def create_transformation(x: float, y: float, theta: float) -> Matrix:
        """3x3 аффинная матрица: поворот + сдвиг."""
        c = math.cos(theta)
        s = math.sin(theta)
        return Matrix([
            [c, -s, x],
            [s,  c, y],
            [0.0, 0.0, 1.0]
        ])

    @staticmethod
    def from_rows(*rows: Vector) -> Matrix:
        vals = [r.elements for r in rows]
        return Matrix(vals)

    @staticmethod
    def from_cols(*cols: Vector) -> Matrix:
        num_rows = cols[0].size()
        vals = []
        for i in range(num_rows):
            row = [c.get(i) for c in cols]
            vals.append(row)
        return Matrix(vals)

    # Accessors
    def get(self, row: int, col: int) -> float:
        return self._data[row * self.cols + col]

    def set(self, row: int, col: int, val: float) -> None:
        self._data[row * self.cols + col] = float(val)

    def __getitem__(self, idx: Union[Tuple[int, int], int]) -> Union[float, List[float]]:
        if isinstance(idx, tuple):
            r, c = idx
            return self.get(r, c)
        return self.get_row(idx)

    def __setitem__(self, idx: Tuple[int, int], val: float) -> None:
        r, c = idx
        self.set(r, c, val)

    def num_rows(self) -> int:
        return self.rows

    def num_cols(self) -> int:
        return self.cols

    def get_row(self, row: int) -> List[float]:
        start = row * self.cols
        return self._data[start:start + self.cols]

    def get_col(self, col: int) -> List[float]:
        return [self._data[r * self.cols + col] for r in range(self.rows)]

    def get_diagonal(self) -> List[float]:
        n = min(self.rows, self.cols)
        return [self.get(i, i) for i in range(n)]

    def get_rows(self) -> List[Vector]:
        from .vector import Vector
        return [Vector(self.get_row(i)) for i in range(self.rows)]

    def get_cols(self) -> List[Vector]:
        from .vector import Vector
        return [Vector(self.get_col(j)) for j in range(self.cols)]

    def to_list(self) -> List[List[float]]:
        return [self.get_row(r) for r in range(self.rows)]

    # Matrix operations
    def plus(self, other: Matrix) -> Matrix:
        if self.rows != other.rows or self.cols != other.cols:
            raise ValueError(f"Размерности матриц не совпадают: {self.rows}x{self.cols} != {other.rows}x{other.cols}")
        data = [a + b for a, b in zip(self._data, other._data)]
        return Matrix.from_flat(data, self.rows, self.cols)

    def minus(self, other: Matrix) -> Matrix:
        if self.rows != other.rows or self.cols != other.cols:
            raise ValueError(f"Размерности матриц не совпадают: {self.rows}x{self.cols} != {other.rows}x{other.cols}")
        data = [a - b for a, b in zip(self._data, other._data)]
        return Matrix.from_flat(data, self.rows, self.cols)

    def times(self, other: Union[Matrix, Vector, float, int]) -> Union[Matrix, Vector]:
        if isinstance(other, (int, float)):
            s = float(other)
            data = [x * s for x in self._data]
            return Matrix.from_flat(data, self.rows, self.cols)

        from .vector import Vector
        if isinstance(other, Vector):
            if self.cols != other.size():
                raise ValueError(f"Размерности cols={self.cols} != vector size={other.size()}")
            result = []
            for i in range(self.rows):
                s = sum(self.get(i, j) * other.get(j) for j in range(self.cols))
                result.append(s)
            return Vector(result)

        if isinstance(other, Matrix):
            if self.cols != other.rows:
                raise ValueError(f"Невозможно умножить матрицы: cols={self.cols} != rows={other.rows}")
            result_data = [0.0] * (self.rows * other.cols)
            for i in range(self.rows):
                for k in range(self.cols):
                    a_ik = self.get(i, k)
                    if abs(a_ik) < 1e-15:
                        continue
                    for j in range(other.cols):
                        result_data[i * other.cols + j] += a_ik * other.get(k, j)
            return Matrix.from_flat(result_data, self.rows, other.cols)

        raise TypeError(f"Неподдерживаемый тип для умножения матрицы: {type(other)}")

    def transpose(self) -> Matrix:
        t_data = [0.0] * (self.rows * self.cols)
        for r in range(self.rows):
            for c in range(self.cols):
                t_data[c * self.rows + r] = self._data[r * self.cols + c]
        return Matrix.from_flat(t_data, self.cols, self.rows)

    def clamp_diagonals(self, epsilon: float) -> Matrix:
        data = self.to_list()
        for i in range(min(self.rows, self.cols)):
            data[i][i] = max(epsilon, data[i][i])
        return Matrix(data)

    def row_swap(self, src_row: int, dest_row: int) -> Matrix:
        data = self.to_list()
        data[src_row], data[dest_row] = data[dest_row], data[src_row]
        return Matrix(data)

    def row_scale(self, row: int, scalar: float) -> Matrix:
        data = self.to_list()
        for j in range(self.cols):
            data[row][j] *= scalar
        return Matrix(data)

    def row_add(self, src_row: int, dest_row: int, scalar: float) -> Matrix:
        data = self.to_list()
        for j in range(self.cols):
            data[dest_row][j] += data[src_row][j] * scalar
        return Matrix(data)

    def _is_pivot_in_col(self, start_row: int, col: int) -> int:
        best = -1
        max_val = 0.0
        for r in range(start_row, self.rows):
            v = abs(self.get(r, col))
            if v > max_val:
                max_val = v
                best = r
        return -1 if max_val == 0.0 else best

    def rref(self, augment: Matrix) -> Pair[Matrix, Matrix]:
        """Приводит систему [A | B] к ступенчатому виду (RREF)."""
        lead_col = 0
        A = self
        B = augment

        # Forward elimination
        for r in range(self.rows):
            if lead_col >= self.cols:
                break
            pivot = A._is_pivot_in_col(r, lead_col)
            while pivot == -1:
                lead_col += 1
                if lead_col >= self.cols:
                    return Pair(A, B)
                pivot = A._is_pivot_in_col(r, lead_col)

            A = A.row_swap(r, pivot)
            B = B.row_swap(r, pivot)

            for r2 in range(r + 1, self.rows):
                val = A.get(r2, lead_col)
                if abs(val) > 1e-15:
                    scalar = -val / A.get(r, lead_col)
                    A = A.row_add(r, r2, scalar)
                    B = B.row_add(r, r2, scalar)
            lead_col += 1

        # Normalize pivot rows
        for r in range(self.rows):
            for c in range(self.cols):
                val = A.get(r, c)
                if abs(val) > 1e-15:
                    inv = 1.0 / val
                    A = A.row_scale(r, inv)
                    B = B.row_scale(r, inv)
                    break

        # Back substitution
        for r in range(self.rows - 1, -1, -1):
            pivot_col = -1
            for c in range(self.cols):
                if abs(A.get(r, c)) > 1e-15:
                    pivot_col = c
                    break
            if pivot_col != -1:
                for r2 in range(r):
                    scalar = -A.get(r2, pivot_col)
                    A = A.row_add(r, r2, scalar)
                    B = B.row_add(r, r2, scalar)

        return Pair(A, B)

    def solve(self, constants: Union[Vector, Matrix]) -> Union[Vector, Matrix]:
        """Решает СЛАУ A * X = constants."""
        from .vector import Vector
        if isinstance(constants, Vector):
            mat_b = constants.to_matrix()
            res = self.rref(mat_b).second
            return Vector(res.get_col(0))
        return self.rref(constants).second

    def minor(self, skip_row: int, skip_col: int) -> Matrix:
        """Возвращает минор матрицы без строки skip_row и столбца skip_col."""
        sub = []
        for i in range(self.rows):
            if i == skip_row:
                continue
            row = []
            for j in range(self.cols):
                if j == skip_col:
                    continue
                row.append(self.get(i, j))
            sub.append(row)
        return Matrix(sub)

    def determinant(self) -> float:
        if self.rows != self.cols:
            raise ValueError("Определитель определен только для квадратных матриц.")
        if self.rows == 0:
            return 1.0
        if self.rows == 1:
            return self.get(0, 0)
        if self.rows == 2:
            return self.get(0, 0) * self.get(1, 1) - self.get(0, 1) * self.get(1, 0)
        if self.rows == 3:
            return (
                self.get(0, 0) * (self.get(1, 1) * self.get(2, 2) - self.get(1, 2) * self.get(2, 1))
                - self.get(0, 1) * (self.get(1, 0) * self.get(2, 2) - self.get(1, 2) * self.get(2, 0))
                + self.get(0, 2) * (self.get(1, 0) * self.get(2, 1) - self.get(1, 1) * self.get(2, 0))
            )

        det = 0.0
        for j in range(self.cols):
            elem = self.get(0, j)
            if abs(elem) > 1e-15:
                sign = 1.0 if (j % 2 == 0) else -1.0
                det += sign * elem * self.minor(0, j).determinant()
        return det

    @staticmethod
    def inverse2x2(matrix: Matrix) -> Matrix:
        if matrix.rows != 2 or matrix.cols != 2:
            raise ValueError("Матрица должна быть 2x2")
        det = matrix.determinant()
        if abs(det) < 1e-12:
            raise ValueError("Сингулярная матрица 2x2 (det == 0)")
        return Matrix([
            [ matrix.get(1, 1) / det, -matrix.get(0, 1) / det],
            [-matrix.get(1, 0) / det,  matrix.get(0, 0) / det],
        ])

    @staticmethod
    def inverse3x3(matrix: Matrix) -> Matrix:
        if matrix.rows != 3 or matrix.cols != 3:
            raise ValueError("Матрица должна быть 3x3")
        det = matrix.determinant()
        if abs(det) < 1e-12:
            raise ValueError("Сингулярная матрица 3x3 (det == 0)")

        inv = [
            [
                (matrix.get(1, 1) * matrix.get(2, 2) - matrix.get(1, 2) * matrix.get(2, 1)) / det,
                -(matrix.get(0, 1) * matrix.get(2, 2) - matrix.get(0, 2) * matrix.get(2, 1)) / det,
                (matrix.get(0, 1) * matrix.get(1, 2) - matrix.get(0, 2) * matrix.get(1, 1)) / det,
            ],
            [
                -(matrix.get(1, 0) * matrix.get(2, 2) - matrix.get(1, 2) * matrix.get(2, 0)) / det,
                (matrix.get(0, 0) * matrix.get(2, 2) - matrix.get(0, 2) * matrix.get(2, 0)) / det,
                -(matrix.get(0, 0) * matrix.get(1, 2) - matrix.get(0, 2) * matrix.get(1, 0)) / det,
            ],
            [
                (matrix.get(1, 0) * matrix.get(2, 1) - matrix.get(1, 1) * matrix.get(2, 0)) / det,
                -(matrix.get(0, 0) * matrix.get(2, 1) - matrix.get(0, 1) * matrix.get(2, 0)) / det,
                (matrix.get(0, 0) * matrix.get(1, 1) - matrix.get(0, 1) * matrix.get(1, 0)) / det,
            ],
        ]
        return Matrix(inv)

    def invert(self) -> Matrix:
        """Вычисляет обратную матрицу."""
        if self.rows != self.cols:
            raise ValueError("Обратная матрица существует только для квадратных матриц.")
        if self.rows == 1:
            val = self.get(0, 0)
            if abs(val) < 1e-12:
                raise ValueError("Сингулярная матрица 1x1")
            return Matrix([[1.0 / val]])
        if self.rows == 2:
            return Matrix.inverse2x2(self)
        if self.rows == 3:
            return Matrix.inverse3x3(self)

        plu = self.ptlu_decomposition()
        y = Matrix.forward_substitute(plu[1], plu[0])
        return Matrix.back_substitute(plu[2], y)

    @staticmethod
    def back_substitute(a: Matrix, b: Union[Vector, Matrix]) -> Union[Vector, Matrix]:
        from .vector import Vector
        if isinstance(b, Vector):
            x = [0.0] * b.size()
            for i in range(b.size() - 1, -1, -1):
                s = b.get(i)
                for j in range(i + 1, b.size()):
                    s -= a.get(i, j) * x[j]
                diag = a.get(i, i)
                if abs(diag) < 1e-7:
                    raise ZeroDivisionError("Матрица сингулярна на диагонали")
                x[i] = s / diag
            return Vector(x)

        x_mat = [[0.0] * b.cols for _ in range(a.rows)]
        for i in range(a.rows - 1, -1, -1):
            diag = a.get(i, i)
            if abs(diag) < 1e-7:
                raise ZeroDivisionError("Матрица сингулярна на диагонали")
            for j in range(b.cols):
                s = b.get(i, j)
                for k in range(i + 1, a.rows):
                    s -= a.get(i, k) * x_mat[k][j]
                x_mat[i][j] = s / diag
        return Matrix(x_mat)

    @staticmethod
    def forward_substitute(a: Matrix, b: Union[Vector, Matrix]) -> Union[Vector, Matrix]:
        from .vector import Vector
        if isinstance(b, Vector):
            x = [0.0] * a.rows
            for i in range(len(x)):
                s = b.get(i)
                for k in range(i):
                    s -= a.get(i, k) * x[k]
                diag = a.get(i, i)
                if abs(diag) < 1e-7:
                    raise ZeroDivisionError("Матрица сингулярна на диагонали")
                x[i] = s / diag
            return Vector(x)

        x_mat = [[0.0] * b.cols for _ in range(a.rows)]
        for i in range(a.rows):
            diag = a.get(i, i)
            if abs(diag) < 1e-7:
                raise ZeroDivisionError("Матрица сингулярна на диагонали")
            for j in range(b.cols):
                s = b.get(i, j)
                for k in range(i):
                    s -= a.get(i, k) * x_mat[k][j]
                x_mat[i][j] = s / diag
        return Matrix(x_mat)

    def ptlu_decomposition(self) -> Tuple[Matrix, Matrix, Matrix]:
        """PLU разложение: P*A = L*U. Возвращает (P, L, U)."""
        if self.rows != self.cols:
            raise ValueError("LU разложение требует квадратной матрицы")

        u = self.to_list()
        p = Matrix.identity(self.rows).to_list()
        l_vals = [[0.0] * self.rows for _ in range(self.rows)]

        for r in range(self.rows):
            pivot_row = r
            max_val = abs(u[r][r])

            for i in range(r + 1, self.rows):
                abs_val = abs(u[i][r])
                if abs_val > max_val:
                    max_val = abs_val
                    pivot_row = i

            if max_val < 1e-7:
                raise ValueError("Матрица сингулярна или близка к сингулярной")

            if pivot_row != r:
                u[r], u[pivot_row] = u[pivot_row], u[r]
                p[r], p[pivot_row] = p[pivot_row], p[r]
                for k in range(r):
                    l_vals[r][k], l_vals[pivot_row][k] = l_vals[pivot_row][k], l_vals[r][k]

            pivot_val = u[r][r]

            for r2 in range(r + 1, self.rows):
                if abs(u[r2][r]) > 1e-15:
                    scalar = -u[r2][r] / pivot_val
                    for c in range(self.cols):
                        u[r2][c] += u[r][c] * scalar
                    l_vals[r2][r] = -scalar

        for i in range(self.rows):
            l_vals[i][i] = 1.0

        return (Matrix(p), Matrix(l_vals), Matrix(u))

    def qr_factorization(self) -> Pair[Matrix, Matrix]:
        """QR разложение матрицы через процесс Грама-Шмидта."""
        from .vector import Vector
        cols = self.get_cols()
        ortho = Vector.gram_schmidt(*cols)

        q_vals = [[0.0] * self.cols for _ in range(self.rows)]
        for j in range(self.cols):
            for i in range(self.rows):
                q_vals[i][j] = ortho[j].get(i)
        q = Matrix(q_vals)

        r_vals = [[0.0] * self.cols for _ in range(self.cols)]
        for i in range(self.cols):
            q_i = Vector(q.get_col(i))
            for j in range(i, self.cols):
                a_j = Vector(self.get_col(j))
                r_vals[i][j] = q_i.dot(a_j)
        r = Matrix(r_vals)
        return Pair(q, r)

    def cholesky_decomposition(self) -> Matrix:
        """Разложение Холецкого A = L * L^T для симметричных положительно определенных матриц."""
        if self.rows != self.cols:
            raise ValueError("Разложение Холецкого требует квадратной матрицы")

        l_vals = [[0.0] * self.rows for _ in range(self.rows)]
        for i in range(self.rows):
            for j in range(i + 1):
                s = self.get(i, j)
                for k in range(j):
                    s -= l_vals[i][k] * l_vals[j][k]

                if i == j:
                    if s <= 0:
                        raise ValueError("Матрица не является положительно определенной")
                    l_vals[i][j] = math.sqrt(s)
                else:
                    l_vals[i][j] = s / l_vals[j][j]
        return Matrix(l_vals)

    def equals(self, other: object, eps: float = 1e-9) -> bool:
        if not isinstance(other, Matrix):
            return False
        if self.rows != other.rows or self.cols != other.cols:
            return False
        for i in range(len(self._data)):
            if abs(self._data[i] - other._data[i]) > eps:
                return False
        return True

    # Operators
    def __add__(self, other: Matrix) -> Matrix:
        return self.plus(other)

    def __sub__(self, other: Matrix) -> Matrix:
        return self.minus(other)

    def __mul__(self, other: Union[Matrix, Vector, float, int]) -> Union[Matrix, Vector]:
        return self.times(other)

    def __rmul__(self, scalar: Union[int, float]) -> Matrix:
        return self.times(float(scalar))

    def __eq__(self, other: object) -> bool:
        return self.equals(other, 1e-9)

    def __repr__(self) -> str:
        rows_str = [f"[{', '.join(f'{x:.4f}' for x in self.get_row(r))}]" for r in range(self.rows)]
        return f"Matrix([\n  " + ",\n  ".join(rows_str) + "\n])"

    # CamelCase aliases
    rotationTransform = rotation_transform
    translationTransform = translation_transform
    createTransformation = create_transformation
    fromRows = from_rows
    fromCols = from_cols
    numRows = num_rows
    numCols = num_cols
    getRow = get_row
    getCol = get_col
    getDiagonal = get_diagonal
    getRows = get_rows
    getCols = get_cols
    clampDiagonals = clamp_diagonals
    rowSwap = row_swap
    rowScale = row_scale
    rowAdd = row_add
    backSubstitute = back_substitute
    forwardSubstitute = forward_substitute
    PTLUDecomposition = ptlu_decomposition
    QRFactorization = qr_factorization
    choleskyDecomposition = cholesky_decomposition
