"""跨流程通用异常类型"""


class RPAEnd(Exception):
    """流程正常结束"""


class WARNING(Exception):
    """业务警告/跳过"""


class LoginError(Exception):
    """登录态失效或登录失败"""


class Continue(Exception):
    """跳过当前循环项，继续下一条"""