import re
from typing import Union


class DataSize(int):
    """字节数包装类，支持 '1G'、'500MB'、'1.5GiB' 等写法。"""

    # 统一按二进制（1024 进制）解释，1G = 1GB = 1GiB = 1024^3
    _UNITS = {
        'B': 1,
        'K': 1024, 'KB': 1024, 'KIB': 1024,
        'M': 1024 ** 2, 'MB': 1024 ** 2, 'MIB': 1024 ** 2,
        'G': 1024 ** 3, 'GB': 1024 ** 3, 'GIB': 1024 ** 3,
        'T': 1024 ** 4, 'TB': 1024 ** 4, 'TIB': 1024 ** 4,
        'P': 1024 ** 5, 'PB': 1024 ** 5, 'PIB': 1024 ** 5,
        'E': 1024 ** 6, 'EB': 1024 ** 6, 'EIB': 1024 ** 6,
        'Z': 1024 ** 7, 'ZB': 1024 ** 7, 'ZIB': 1024 ** 7,
        'Y': 1024 ** 8, 'YB': 1024 ** 8, 'YIB': 1024 ** 8,
    }

    _PARSE_RE = re.compile(r'^\s*(-?\d+(?:\.\d+)?)\s*([A-Za-z]*)\s*$')

    def __new__(cls, value: Union[str, int, float]):
        # noinspection PyTypeChecker
        return super().__new__(cls, cls._to_bytes(value))

    # ---------- 构造与解析 ----------
    @classmethod
    def _to_bytes(cls, value) -> int:
        if isinstance(value, DataSize):
            return int(value)
        if isinstance(value, bool):  # 拒绝 bool，避免 True/False 被隐式当作 1/0 字节
            raise TypeError(f'不支持 bool 类型: {value!r}')
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str):
            m = cls._PARSE_RE.match(value)
            if not m:
                raise ValueError(f'无法解析数据大小: {value!r}')
            num_str, unit = m.group(1), m.group(2).upper()
            num = float(num_str)
            if not unit:  # 无单位视为字节
                return int(num)
            if unit not in cls._UNITS:
                raise ValueError(f'未知单位 {unit!r}（输入: {value!r}）')
            return int(num * cls._UNITS[unit])
        raise TypeError(f'不支持的类型: {type(value).__name__}')

    @classmethod
    def from_text(cls, text: str):
        """从任意文本中提取第一个数据大小，如 '10G波道' -> DataSize('10G')。"""
        m = re.search(r'(\d+(?:\.\d+)?)\s*([KMGTPEZY]?i?B?)', text, re.IGNORECASE)
        if not m:
            return cls(0)
        return cls(m.group(1) + m.group(2))

    # ---------- 辅助方法 ----------
    def to(self, unit: str) -> float:
        """换算到指定单位，返回 float，例如 d.to('GB')。"""
        u = unit.upper()
        if u not in self._UNITS:
            raise ValueError(f'未知单位: {unit!r}')
        return int(self) / self._UNITS[u]

    def human(self) -> str:
        """自动挑选合适单位显示。"""
        n = abs(int(self))
        for unit, factor in (
                ('YB', 1024 ** 8), ('ZB', 1024 ** 7), ('EB', 1024 ** 6), ('PB', 1024 ** 5),
                ('TB', 1024 ** 4), ('GB', 1024 ** 3), ('MB', 1024 ** 2), ('KB', 1024),
        ):
            if n >= factor:
                return f'{int(self) / factor:.2f}{unit}'
        return f'{int(self)}B'

    def __repr__(self):
        return f'DataSize({self.human()})'

    def __format__(self, spec: str) -> str:
        if not spec:
            return self.human()
        # 把 spec 末尾的字母当作单位，如 '.2fGiB'、'GB'
        m = re.match(r'^(.*?)([A-Za-z]+)$', spec)
        if m:
            num_spec = m.group(1).strip()
            unit = m.group(2).upper()
            # 长度 >=2 或恰为 'B'，避免与 Python 格式符 b/c/d/e/g/n/o/s/x/X 冲突
            if unit in self._UNITS and (len(unit) >= 2 or unit == 'B'):
                val = int(self) / self._UNITS[unit]
                prefix = format(val, num_spec) if num_spec else format(val, 'g')
                return prefix + unit
        return format(int(self), spec)


if __name__ == '__main__':
    print(a := DataSize.from_text('1G'))
    print(b := DataSize.from_text(''))
    print(a > b)
