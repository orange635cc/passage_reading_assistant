"""工作区备份导出与导入（ZIP，manifest 校验，整体回滚）。"""

import json
import os
import shutil
import zipfile

from .. import clock
from ..errors import AppError
from . import paths, quota

MANIFEST_VERSION = 1
LEXICON_FILES = ("config/lexicon.json", "config/lexicon-changes.jsonl")


def _lexicon_version(root):
    path = os.path.join(root, "config", "lexicon.json")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return int(data.get("version") or 0)
    except (OSError, ValueError, TypeError):
        return 0


def _rmtree(path):
    shutil.rmtree(path, ignore_errors=True)


def _is_pdf(path):
    try:
        with open(path, "rb") as handle:
            return handle.read(5) == b"%PDF-"
    except OSError:
        return False


def export_zip(target_path, on_progress=None):
    root = paths.data_dir()
    target = os.path.abspath(os.fspath(target_path))
    root_real = os.path.realpath(root)
    target_real = os.path.realpath(target)
    if target_real == root_real or target_real.startswith(root_real + os.sep):
        raise AppError("E_PATH_FORBIDDEN", detail="导出路径不能位于数据目录内部")
    entries = []
    for sub in ("batches", "records"):
        base = os.path.join(root, sub)
        if not os.path.isdir(base):
            continue
        for dir_path, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in (".staging", "translations", "imports")]
            for name in files:
                if name.endswith((".tmp", ".bak")):
                    continue
                if name == "source.pdf":
                    # 双重保险：原文不进入备份（_is_pdf 已排除，显式再拦一次）
                    continue
                full = os.path.join(dir_path, name)
                rel = os.path.relpath(full, root).replace("\\", "/")
                entries.append((full, rel))
    for rel in LEXICON_FILES:
        full = os.path.join(root, *rel.split("/"))
        if os.path.isfile(full):
            entries.append((full, rel))
    os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
    tmp = target + ".tmp"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
            manifest = {
                "format_version": MANIFEST_VERSION,
                "exported_at": clock.now_iso(),
                "scale": {"files": len(entries)},
                "lexicon_version": _lexicon_version(root),
            }
            archive.writestr(
                "manifest.json",
                json.dumps(manifest, ensure_ascii=False, separators=(",", ":")),
            )
            total = len(entries)
            for index, (full, rel) in enumerate(entries, start=1):
                if not _is_pdf(full):
                    archive.write(full, rel)
                if on_progress:
                    on_progress(index, total)
        os.replace(tmp, target)
    except OSError as exc:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise AppError("E_WRITE_FAILED", detail=str(exc))
    return {"target": target, "files": len(entries)}


def import_zip(source_path, strategy="replace"):
    root = paths.data_dir()
    source = os.path.abspath(os.fspath(source_path))
    if not os.path.exists(source):
        raise AppError("E_NOT_FOUND", detail="备份文件不存在")
    if strategy not in ("replace", "merge"):
        raise AppError("E_FIELD_INVALID", detail="strategy 只能为 replace 或 merge")
    staging = os.path.join(root, "imports", clock.now_iso().replace(":", ""))
    try:
        with zipfile.ZipFile(source) as archive:
            bad = archive.testzip()
            if bad:
                raise AppError("E_BACKUP_INCOMPATIBLE", detail="CRC 校验失败: " + str(bad))
            names = archive.namelist()
            if "manifest.json" not in names:
                raise AppError("E_BACKUP_INCOMPATIBLE", detail="缺少 manifest.json")
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            if int(manifest.get("format_version", 0)) != MANIFEST_VERSION:
                raise AppError("E_BACKUP_INCOMPATIBLE", detail="备份格式版本不兼容")
            os.makedirs(staging, exist_ok=True)
            for member in names:
                normalized = member.replace("\\", "/")
                if normalized.startswith("/") or ".." in normalized.split("/"):
                    raise AppError("E_BACKUP_INCOMPATIBLE", detail="非法归档路径: " + member)
            archive.extractall(staging)
        return _apply_import(root, staging, strategy)
    except AppError:
        _rmtree(staging)
        raise
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        _rmtree(staging)
        raise AppError("E_BACKUP_INCOMPATIBLE", detail=str(exc))


def _apply_import(root, staging, strategy):
    src_batches = os.path.join(staging, "batches")
    src_records = os.path.join(staging, "records")
    dst_batches = os.path.join(root, "batches")
    dst_records = os.path.join(root, "records")
    if strategy == "merge" and os.path.isdir(src_batches):
        for bid in os.listdir(src_batches):
            if os.path.exists(os.path.join(dst_batches, bid)):
                _rmtree(staging)
                raise AppError("E_BACKUP_INCOMPATIBLE", detail="批次 ID 冲突: " + bid)
    os.makedirs(dst_batches, exist_ok=True)
    os.makedirs(dst_records, exist_ok=True)
    if os.path.isdir(src_batches):
        for bid in os.listdir(src_batches):
            src = os.path.join(src_batches, bid)
            dst = os.path.join(dst_batches, bid)
            if os.path.exists(dst):
                _rmtree(dst)
            shutil.move(src, dst)
    lexicon_imported = False
    src_config = os.path.join(staging, "config")
    if os.path.isdir(src_config):
        dst_config = os.path.join(root, "config")
        os.makedirs(dst_config, exist_ok=True)
        for rel in LEXICON_FILES:
            name = rel.split("/")[-1]
            src = os.path.join(src_config, name)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(dst_config, name))
                lexicon_imported = True
    if os.path.isdir(src_records):
        for name in os.listdir(src_records):
            src = os.path.join(src_records, name)
            dst = os.path.join(dst_records, name)
            if os.path.isdir(src):
                if os.path.exists(dst):
                    _rmtree(dst)
                shutil.move(src, dst)
            else:
                shutil.copy2(src, dst)
    _rmtree(staging)
    quota.refresh()
    return {
        "imported": True,
        "strategy": strategy,
        "lexicon_imported": lexicon_imported,
    }