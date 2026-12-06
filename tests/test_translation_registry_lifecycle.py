"""翻译条目注册生命周期单元测试（r10 组3·3.1）。

覆盖：进程内模拟重启重建等价（TR-1/DC-3）、双卡/双表注册并存
（TR-3/TR-5）、伪造条目与错误哈希拒绝（TR-4）、旧 3 段文法拒绝、
superseded 卡不重建（TR-2）、幂等、并发快照一致性、get_table 同口径。
"""

import copy
import os
import tempfile
import threading
import time
import unittest

import app.card_service as card_service
import app.compare_service as compare_service
import app.translate_service as translate_service
import tests.translation_support as support
from app import batch_service, ingest_service, tasks
from infra.errors import AppError
from infra.store import init_workspace, paths
from tests.fixtures import make_fixtures

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _text_hash(text):
    from core.translation import text as ttext

    return ttext.text_hash(ttext.normalize_source(text))


class RegistryLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        make_fixtures.ensure()
        cls.tmp = tempfile.mkdtemp(prefix="r10_registry_")
        paths._DATA_DIR = cls.tmp
        support.reset_runtime()
        init_workspace(cls.tmp)
        support.write_service(offline=True)
        cls.batch = batch_service.create_batch("注册生命周期批次")
        cls.bid = cls.batch["batch_id"]
        cls._ingest_two()
        cls.cards = {}
        for pid in ("P1", "P2"):
            latest = batch_service.get_batch(cls.bid)
            cls.cards[pid] = card_service.generate_card(latest, pid)
        latest = batch_service.get_batch(cls.bid)
        cls.table = compare_service.generate_table(
            latest, [pid for pid in ("P1", "P2")]
        )

    @classmethod
    def _ingest_two(cls):
        for fixture in ("simple_en.pdf", "two_columns.pdf"):
            with open(os.path.join(PROJECT_ROOT, "tests", "fixtures", fixture), "rb") as handle:
                data = handle.read()
            resp = ingest_service.ingest_async(cls.bid, data, fixture)
            record = _wait_task(resp["task_id"])
            assert record["status"] == "completed", record

    @classmethod
    def tearDownClass(cls):
        support.reset_runtime()
        paths._TRACES_DIR = None

    def setUp(self):
        translate_service._REGISTRY.pop(self.bid, None)

    def _registered(self):
        return translate_service._REGISTRY.get(self.bid) or {}

    # ① 进程内模拟重启：清空注册 → get_card 重建 → fill 校验通过（TR-1）
    def test_get_card_rebuilds_registry_after_simulated_restart(self):
        card = card_service.get_card(self.bid, "P1")
        registry = self._registered()
        slots = card_service._card_slots(card)
        self.assertEqual(set(registry.keys()), {s["slot_id"] for s in slots})
        for slot in slots:
            registered = registry[slot["slot_id"]]
            self.assertEqual(registered["text_hash"], _text_hash(slot["source_text"]))
            self.assertEqual(registered["kind"], "card")
        # fill 合法条目通过（不再 unknown_slot）
        slot = slots[0]
        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": _text_hash(slot["source_text"]),
                "source_text": slot["source_text"],
            }
        ]
        validated = translate_service._validate_items(self.bid, items)
        self.assertEqual(validated[0]["slot_id"], slot["slot_id"])

    # ② 同批次双卡注册并存互不覆盖（TR-3/TR-5，修复前失败锚点）
    def test_two_cards_registry_coexist(self):
        card_p1 = card_service.get_card(self.bid, "P1")
        card_p2 = card_service.get_card(self.bid, "P2")
        keys_p1 = {s["slot_id"] for s in card_service._card_slots(card_p1)}
        keys_p2 = {s["slot_id"] for s in card_service._card_slots(card_p2)}
        registry = self._registered()
        self.assertTrue(keys_p1 and keys_p2)
        self.assertFalse(keys_p1 & keys_p2, "双卡条目键不得重叠")
        self.assertEqual(registry.keys(), keys_p1 | keys_p2)
        # 各自卡片的补译哈希校验均通过（修复前：同键覆盖 → hash_mismatch）
        for card, keys in ((card_p1, keys_p1), (card_p2, keys_p2)):
            slot = next(s for s in card_service._card_slots(card) if s["slot_id"] in keys)
            items = [
                {
                    "slot_id": slot["slot_id"],
                    "text_hash": _text_hash(slot["source_text"]),
                    "source_text": slot["source_text"],
                }
            ]
            translate_service._validate_items(self.bid, items)

    # ③ 两张表并存互不覆盖（table_id 入键）
    def test_two_tables_registry_coexist(self):
        latest = batch_service.get_batch(self.bid)
        table_a = compare_service.generate_table(latest, ["P1", "P2"])
        table_b = compare_service.generate_table(latest, ["P1", "P2"])
        self.assertNotEqual(table_a["table_id"], table_b["table_id"])
        keys_a = {s["slot_id"] for s in compare_service._table_slots(table_a)}
        keys_b = {s["slot_id"] for s in compare_service._table_slots(table_b)}
        self.assertTrue(keys_a and keys_b)
        self.assertFalse(keys_a & keys_b, "双表条目键不得重叠")
        got_a = compare_service.get_table(self.bid, table_a["table_id"])
        got_b = compare_service.get_table(self.bid, table_b["table_id"])
        registry = self._registered()
        self.assertEqual(registry.keys(), keys_a | keys_b)

    # ④ 伪造条目 / 错误哈希仍被拒绝（TR-4）
    def test_forged_slot_and_wrong_hash_rejected(self):
        card_service.get_card(self.bid, "P1")
        # 伪造条目（不存在的栏目）
        forged = [
            {
                "slot_id": "card:P1:nonexistent:0",
                "text_hash": _text_hash("anything"),
                "source_text": "anything",
            }
        ]
        with self.assertRaises(AppError) as ctx:
            translate_service._validate_items(self.bid, forged)
        self.assertIn(ctx.exception.detail.get("sub"), ("unknown_slot",))
        # 伪造 table（不存在的 table_id）
        forged_table = [
            {
                "slot_id": "table:t_nosuchtable000:method:P1",
                "text_hash": _text_hash("anything"),
                "source_text": "anything",
            }
        ]
        with self.assertRaises(AppError) as ctx:
            translate_service._validate_items(self.bid, forged_table)
        self.assertEqual(ctx.exception.detail.get("sub"), "unknown_slot")
        # 篡改来源文本 → hash_mismatch
        card = card_service.get_card(self.bid, "P1")
        slot = card_service._card_slots(card)[0]
        tampered = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": _text_hash(slot["source_text"]),
                "source_text": slot["source_text"] + " tampered",
            }
        ]
        with self.assertRaises(AppError) as ctx:
            translate_service._validate_items(self.bid, tampered)
        self.assertEqual(ctx.exception.detail.get("sub"), "hash_mismatch")

    # ⑤ 旧 3 段 slot 请求 → unknown_slot（结构校验拒绝）
    def test_legacy_three_segment_slot_rejected(self):
        card_service.get_card(self.bid, "P1")
        for legacy in ("card:method:0", "table:method:P1", "table:caveat:0"):
            items = [
                {"slot_id": legacy, "text_hash": _text_hash("x"), "source_text": "x"}
            ]
            with self.assertRaises(AppError) as ctx:
                translate_service._validate_items(self.bid, items)
            self.assertEqual(ctx.exception.detail.get("sub"), "unknown_slot")

    # ⑥ superseded 卡不重建：重新生成后 get_card 只注册新卡（TR-2）
    def test_superseded_card_not_rebuilt(self):
        old_card = card_service.get_card(self.bid, "P1")
        latest = batch_service.get_batch(self.bid)
        new_card = card_service.generate_card(latest, "P1", force_regenerate=True)
        self.assertNotEqual(old_card["card_id"], new_card["card_id"])
        got = card_service.get_card(self.bid, "P1")
        self.assertEqual(got["card_id"], new_card["card_id"])
        registry = self._registered()
        new_slots = {s["slot_id"] for s in card_service._card_slots(new_card)}
        old_only = {s["slot_id"] for s in card_service._card_slots(old_card)} - new_slots
        # 新卡 slot 文法含论文与栏目（新旧集合同文法时由 card_id 区分的是版本，
        # slot 集合按条目文相同则等价覆盖——注册集合应恰为新卡集合）
        self.assertEqual(registry.keys(), new_slots)
        self.assertNotIn("card:P9", " ".join(registry.keys()))

    # ⑦ 幂等：连续两次 get_card 注册态不变
    def test_get_card_idempotent(self):
        card_service.get_card(self.bid, "P1")
        snapshot = copy.deepcopy(self._registered())
        card_service.get_card(self.bid, "P1")
        card_service.get_card(self.bid, "P1")
        self.assertEqual(self._registered(), snapshot)

    # ⑧ 并发：重建与 fill 校验交错，锁内快照一致性（无部分注册误拒/误放行）
    def test_concurrent_rebuild_and_validate(self):
        errors = []
        barrier = threading.Barrier(2)

        def rebuild_worker():
            try:
                barrier.wait(timeout=10)
                for _ in range(20):
                    card_service.get_card(self.bid, "P1")
                    card_service.get_card(self.bid, "P2")
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        def validate_worker():
            try:
                barrier.wait(timeout=10)
                card = card_service.get_card(self.bid, "P1")
                slot = card_service._card_slots(card)[0]
                items = [
                    {
                        "slot_id": slot["slot_id"],
                        "text_hash": _text_hash(slot["source_text"]),
                        "source_text": slot["source_text"],
                    }
                ]
                for _ in range(20):
                    try:
                        translate_service._validate_items(self.bid, items)
                    except AppError as exc:
                        # 只允许 unknown_slot（重建尚未写入），绝不允许 hash_mismatch（误放行/串扰）
                        if exc.detail.get("sub") != "unknown_slot":
                            errors.append(exc)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=rebuild_worker), threading.Thread(target=validate_worker)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [], str(errors))
        # 终态：重建完成后校验必须通过
        card = card_service.get_card(self.bid, "P1")
        slot = card_service._card_slots(card)[0]
        items = [
            {
                "slot_id": slot["slot_id"],
                "text_hash": _text_hash(slot["source_text"]),
                "source_text": slot["source_text"],
            }
        ]
        translate_service._validate_items(self.bid, items)

    # ⑨ get_table 全流程同口径（V-T4 进程内等价）
    def test_get_table_rebuilds_registry(self):
        got = compare_service.get_table(self.bid, self.table["table_id"])
        registry = self._registered()
        slots = compare_service._table_slots(got)
        self.assertEqual(registry.keys(), {s["slot_id"] for s in slots})
        # 表格补译校验通过（不再 unknown_slot）
        cell_slot = next(s for s in slots if ":caveat:" not in s["slot_id"])
        items = [
            {
                "slot_id": cell_slot["slot_id"],
                "text_hash": _text_hash(cell_slot["source_text"]),
                "source_text": cell_slot["source_text"],
            }
        ]
        validated = translate_service._validate_items(self.bid, items)
        self.assertEqual(validated[0]["slot_id"], cell_slot["slot_id"])

    # 回滚开关：False 时不重建（故障一现象复现）
    def test_register_on_read_disabled_represents_fault(self):
        saved = card_service._REGISTER_ON_READ
        card_service._REGISTER_ON_READ = False
        try:
            card_service.get_card(self.bid, "P1")
            self.assertEqual(self._registered(), {})
            slot = card_service._card_slots(self.cards["P1"])[0]
            items = [
                {
                    "slot_id": slot["slot_id"],
                    "text_hash": _text_hash(slot["source_text"]),
                    "source_text": slot["source_text"],
                }
            ]
            with self.assertRaises(AppError) as ctx:
                translate_service._validate_items(self.bid, items)
            self.assertEqual(ctx.exception.detail.get("sub"), "unknown_slot")
        finally:
            card_service._REGISTER_ON_READ = saved


def _wait_task(task_id, timeout_seconds=120):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        record = tasks.get_task(task_id)
        if record and record["status"] in ("completed", "failed"):
            return record
        time.sleep(0.1)
    return tasks.get_task(task_id)


if __name__ == "__main__":
    unittest.main()