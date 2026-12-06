"""r15 组2：结果引用纯函数（AR-64/AR-65）。

只产出指向速读卡/对比表的轻量引用，不携带正文、路径或凭据。
空值按原样透传，由调用方判空（前端以 ``null`` 表示无可用引用）。
仅标准库/无 IO、无业务层 import（core 层依赖方向约束）。
"""


def for_card(card_id):
    """速读卡引用：``{type: "card", card_id: ...}``。"""
    return {"type": "card", "card_id": card_id}


def for_table(table_id):
    """对比表引用：``{type: "table", table_id: ...}``。"""
    return {"type": "table", "table_id": table_id}