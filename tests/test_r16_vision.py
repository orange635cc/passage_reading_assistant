"""r16 5.6：视觉解析门控、限额、降级矩阵与零落盘（临时工作区、零真实网络）。"""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import app.qa_service as qa_service
import app.vision_service as vision_service
import tests.translation_support as support
from app import repo
from infra import llm_client
from infra.errors import AppError
from infra.store import init_workspace, paths
from web import handler

IMAGE = {"page": 1, "mime": "image/jpeg", "data": "QUJD"}  # 解码 3 字节
VISION = {"paper_id": "P1", "page": 1, "lang": "en"}


def _image(page=1, decoded_bytes=3, mime="image/jpeg"):
    length = (decoded_bytes * 4 + 2) // 3
    length = ((length + 3) // 4) * 4
    return {"page": page, "mime": mime, "data": "A" * length}


class R16VisionTests(unittest.TestCase):
    def setUp(self):
        self._old_dir = paths._DATA_DIR
        self.tmp = tempfile.mkdtemp(prefix="r16_vision_")
        paths._DATA_DIR = self.tmp
        init_workspace(self.tmp)
        support.reset_runtime()
        support.write_service(offline=False)
        support.write_model(
            address="http://127.0.0.1:9/v1", credential="secret-cred", last_test_ok=True
        )
        self.batch = support.make_batch(
            support.BATCH_ID,
            [
                {
                    "paper_id": "P1",
                    "title": "Paper 1",
                    "paragraphs": [support.paragraph("The method uses a transformer.", 1, 1)],
                    "page_count": 2,
                }
            ],
        )

    def tearDown(self):
        support.reset_runtime()
        paths._DATA_DIR = self._old_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- 5.2 门控 ----

    def test_gate_requires_explicit(self):
        cfg = vision_service._model_config()
        self.assertEqual(vision_service.gate(cfg, explicit=False)["reason"], "not_explicit")

    def test_offline_degrades_without_outbound(self):
        support.write_service(offline=True)
        with mock.patch.object(
            llm_client, "complete_vision", side_effect=AssertionError("离线不得外发")
        ) as call:
            result = vision_service.parse_page({}, {"images": [IMAGE], "vision": VISION})
        self.assertEqual(call.call_count, 0)
        self.assertEqual(result["status"], "degraded")
        self.assertEqual(result["degraded_reason"], "vision_offline")

    def test_unconfigured_degrades_without_outbound(self):
        support.write_model(model="m")  # 无 address
        with mock.patch.object(llm_client, "complete_vision") as call:
            result = vision_service.parse_page({}, {"images": [IMAGE], "vision": VISION})
        self.assertEqual(call.call_count, 0)
        self.assertEqual(result["degraded_reason"], "vision_not_configured")

    def test_untested_degrades_without_outbound(self):
        support.write_model(address="http://127.0.0.1:9/v1", last_test_ok=False)
        with mock.patch.object(llm_client, "complete_vision") as call:
            result = vision_service.parse_page({}, {"images": [IMAGE], "vision": VISION})
        self.assertEqual(call.call_count, 0)
        self.assertEqual(result["degraded_reason"], "vision_untested")

    def test_disabled_switch_degrades_without_outbound(self):
        with mock.patch.object(vision_service, "VISION_PARSE_ENABLED", False):
            with mock.patch.object(llm_client, "complete_vision") as call:
                result = vision_service.parse_page({}, {"images": [IMAGE], "vision": VISION})
        self.assertEqual(call.call_count, 0)
        self.assertEqual(result["degraded_reason"], "vision_disabled")

    # ---- 5.2 限额 ----

    def test_too_many_pages_rejected(self):
        images = [_image(page=n) for n in (1, 2, 3)]
        with self.assertRaises(AppError) as ctx:
            vision_service.parse_page({}, {"images": images, "vision": VISION})
        self.assertEqual(ctx.exception.code, "E_REQUEST_TOO_LARGE")

    def test_page_too_large_rejected(self):
        images = [_image(decoded_bytes=vision_service.MAX_PAGE_BYTES + 4)]
        with self.assertRaises(AppError) as ctx:
            vision_service.parse_page({}, {"images": images, "vision": VISION})
        self.assertEqual(ctx.exception.code, "E_REQUEST_TOO_LARGE")
        self.assertEqual(ctx.exception.detail, {"sub": "page_too_large"})

    def test_body_too_large_rejected(self):
        images = [_image(page=1, decoded_bytes=1200000), _image(page=2, decoded_bytes=1200000)]
        with self.assertRaises(AppError) as ctx:
            vision_service.parse_page({}, {"images": images, "vision": VISION})
        self.assertEqual(ctx.exception.code, "E_REQUEST_TOO_LARGE")
        self.assertEqual(ctx.exception.detail, {"sub": "body_too_large"})

    def test_invalid_image_payload_rejected(self):
        cases = [
            [],
            [{"page": 0, "mime": "image/jpeg", "data": "QUJD"}],
            [{"page": 1, "mime": "image/gif", "data": "QUJD"}],
            [{"page": 1, "mime": "image/jpeg", "data": "data:image/jpeg;base64,QUJD"}],
            [{"page": True, "mime": "image/jpeg", "data": "QUJD"}],
        ]
        for images in cases:
            with self.assertRaises(AppError) as ctx:
                vision_service.validate_images(images)
            self.assertEqual(ctx.exception.code, "E_FIELD_INVALID", images)

    # ---- 5.2 降级映射 ----

    def test_success_marks_model_vision(self):
        with mock.patch.object(llm_client, "complete_vision", return_value="页面文本") as call:
            result = vision_service.parse_page({}, {"images": [IMAGE], "vision": VISION})
        self.assertEqual(call.call_count, 1)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["source"], "model_vision")
        self.assertEqual(result["text"], "页面文本")
        self.assertEqual(result["page"], 1)

    def test_http_4xx_maps_unsupported(self):
        with mock.patch.object(
            llm_client, "complete_vision", side_effect=AppError("E_MODEL_UNAVAILABLE", detail="400")
        ):
            result = vision_service.parse_page({}, {"images": [IMAGE], "vision": VISION})
        self.assertEqual(result["status"], "degraded")
        self.assertEqual(result["degraded_reason"], "vision_unsupported")

    def test_timeout_maps_vision_timeout(self):
        with mock.patch.object(llm_client, "complete_vision", side_effect=TimeoutError("slow")):
            result = vision_service.parse_page({}, {"images": [IMAGE], "vision": VISION})
        self.assertEqual(result["status"], "timeout")
        self.assertEqual(result["degraded_reason"], "vision_timeout")

    # ---- 5.3 请求体 ----

    def test_complete_vision_payload_structure(self):
        cfg = {
            "offline": False,
            "address": "http://127.0.0.1:9/v1",
            "model": "m",
            "credential": "secret-cred",
        }
        with mock.patch.object(
            llm_client, "_post_json", return_value='{"choices":[{"message":{"content":"ok"}}]}'
        ) as post:
            text = llm_client.complete_vision(cfg, "提示", [IMAGE], timeout=5)
        self.assertEqual(text, "ok")
        payload = post.call_args.args[1]
        content = payload["messages"][0]["content"]
        self.assertEqual(content[0], {"type": "text", "text": "提示"})
        self.assertEqual(
            content[1]["image_url"]["url"], "data:image/jpeg;base64,QUJD"
        )
        self.assertNotIn("secret-cred", str(payload))

    # ---- 5.4 问答短路与零落盘 ----

    def test_visual_purpose_writes_no_record(self):
        records_dir = os.path.join(paths.batch_dir(support.BATCH_ID), "records")
        before = sorted(os.listdir(records_dir))
        with mock.patch.object(llm_client, "complete_vision", return_value="页面文本"):
            result = qa_service.ask(
                self.batch,
                "",
                purpose="visual",
                images=[IMAGE],
                vision=VISION,
            )
        self.assertEqual(result["vision"]["status"], "ok")
        self.assertEqual(sorted(os.listdir(records_dir)), before)

    def test_visual_purpose_skips_trace(self):
        traces_dir = paths.traces_dir()
        before = sorted(os.listdir(traces_dir)) if os.path.isdir(traces_dir) else []
        with mock.patch.object(llm_client, "complete_vision", return_value="页面文本"):
            qa_service.ask(self.batch, "", purpose="visual", images=[IMAGE], vision=VISION)
        after = sorted(os.listdir(traces_dir)) if os.path.isdir(traces_dir) else []
        self.assertEqual(after, before)

    def test_logs_never_contain_image_base64(self):
        data = "QUJDREVGR0g="
        image = {"page": 1, "mime": "image/png", "data": data}
        fake_logger = mock.Mock()
        with mock.patch.object(vision_service.logger, "get_logger", return_value=fake_logger):
            with mock.patch.object(llm_client, "complete_vision", return_value="ok"):
                vision_service.parse_page({}, {"images": [image], "vision": VISION})
        rendered = ""
        for call in fake_logger.info.call_args_list + fake_logger.warning.call_args_list:
            rendered += " ".join(str(arg) for arg in call.args) + str(call.kwargs)
        self.assertNotIn(data, rendered)
        self.assertNotIn("secret-cred", rendered)

    # ---- 5.4 handler 校验与离线链路 ----

    def test_handler_rejects_illegal_visual_payload(self):
        cases = [
            {"purpose": "video", "images": [IMAGE], "vision": VISION},
            {"purpose": "visual", "images": [], "vision": VISION},
            {"purpose": "visual", "images": [IMAGE], "vision": "bad"},
            {"purpose": "visual", "images": [IMAGE], "vision": {"paper_id": "P1", "page": 0}},
        ]
        for body in cases:
            with self.assertRaises(AppError) as ctx:
                handler.ApiHandler.api_qa(None, {"bid": support.BATCH_ID}, body, {})
            self.assertEqual(ctx.exception.code, "E_FIELD_INVALID", body)

    def test_handler_rejects_path_traversal_paper_id(self):
        body = {
            "purpose": "visual",
            "images": [IMAGE],
            "vision": {"paper_id": "../x", "page": 1},
        }
        with self.assertRaises(AppError) as ctx:
            handler.ApiHandler.api_qa(None, {"bid": support.BATCH_ID}, body, {})
        self.assertEqual(ctx.exception.code, "E_PATH_FORBIDDEN")

    def test_offline_visual_via_handler_never_calls_model(self):
        support.write_service(offline=True)
        body = {"purpose": "visual", "images": [IMAGE], "vision": VISION}
        with mock.patch.object(
            llm_client, "complete_vision", side_effect=AssertionError("离线不得外发")
        ) as call:
            result = handler.ApiHandler.api_qa(None, {"bid": support.BATCH_ID}, body, {})
        self.assertEqual(call.call_count, 0)
        self.assertEqual(result["vision"]["degraded_reason"], "vision_offline")

    def test_legacy_qa_without_purpose_unchanged(self):
        result = qa_service.ask(self.batch, "method", paper_ids=["P1"])
        self.assertIn("record_id", result)
        self.assertNotIn("vision", result)
        self.assertIn("groups", result)


if __name__ == "__main__":
    unittest.main()