"""标识生成与引用格式化（全仓库唯一来源）。"""

import uuid
from datetime import datetime


def _rand4():
    return uuid.uuid4().hex[:4]


def _ulid_like():
    return uuid.uuid4().hex[:12]


def batch_id():
    return "b_" + datetime.now().strftime("%Y%m%d%H%M%S") + "_" + _rand4()


def paper_id(index):
    return "P" + str(int(index))


def card_id():
    return "c_" + _ulid_like()


def table_id():
    return "t_" + _ulid_like()


def task_id():
    return "k_" + _ulid_like()


def record_id():
    return "q_" + _ulid_like()


def trace_id():
    return "tr_" + _ulid_like()


def anchor_label(paper_id_value, page, para):
    return "{} · 第 {} 页 · 第 {} 段".format(paper_id_value, page, para)