"""业务模块集合。

每个模块是垂直切片：router / service / repository / models / schemas / events。
模块之间只允许通过 `__init__` 导出的 service 或领域事件通信（CI 有边界测试守护）。
"""
