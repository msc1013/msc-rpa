"""浏览器 CLI 的统一错误类型。"""


class BrowserError(Exception):
    """可序列化为 JSON 的业务错误。"""

    def __init__(self, code: str, message: str, hint: str | None = None, exit_code: int = 1):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.exit_code = exit_code

    def to_dict(self) -> dict:
        error = {'code': self.code, 'message': self.message}
        if self.hint:
            error['hint'] = self.hint
        return {'ok': False, 'error': error}
