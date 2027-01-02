"""给 AI 使用的浏览器操控层（CLI JSON 协议）。

与 ``msc.patchright`` 的通用浏览器底层分开：
- ``msc.browser.session``：每次 CLI 调用连接 / 断开 Chrome
- ``msc.browser.snapshot``：页面快照、元素 ref、标注截图
- ``msc.browser.actions``：页面动作封装
- ``msc.browser.cli``：命令行入口
"""
