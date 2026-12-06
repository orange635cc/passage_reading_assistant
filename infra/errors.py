"""统一异常类型与错误码映射。"""

ERROR_CODES = {
    "E_READING_CONFIG": (409, "请先在设置中启用并配置模型，才能阅读论文", False),
    "E_READING_FAILED": (502, "模型阅读未完成，请重试", True),
    "E_FILE_TYPE": (415, "文件格式不支持", False),
    "E_FILE_SIZE": (413, "文件超出容量或页数上限", False),
    "E_NO_TEXT_LAYER": (422, "文件不含文本层（可能是扫描件）", False),
    "E_TEXT_UNREADABLE": (422, "文本层不可读（编码无法还原）", False),
    "E_PARSE_FAILED": (422, "文件解析失败（结构损坏）", True),
    "E_PARSE_UNSUPPORTED": (422, "文件包含加密或不支持的特性", False),
    "E_PARSE_INTERRUPTED": (409, "解析被中断，可继续重试", True),
    "E_TIMEOUT": (504, "任务处理超时", True),
    "E_OUT_OF_SCOPE": (200, "未在已入库论文中找到依据", True),
    "E_ANCHOR_INVALID": (422, "引用定位校验未通过", True),
    "E_BATCH_LIMIT": (400, "数量超出允许范围", False),
    "E_STORAGE_QUOTA": (507, "数据目录容量不足", True),
    "E_DISK_FULL": (507, "磁盘剩余空间不足", True),
    "E_WRITE_FAILED": (500, "写入失败（文件被占用或权限不足）", True),
    "E_DIR_NOT_WRITABLE": (500, "数据目录不可写", False),
    "E_MODEL_UNAVAILABLE": (200, "模型服务不可用，已降级", True),
    "E_MODEL_UNAUTHORIZED": (200, "模型服务授权失败，已降级", False),
    "E_SERVICE_DOWN": (503, "本地服务不可用", True),
    "E_PORT_IN_USE": (500, "端口已被占用", True),
    "E_ENV_UNSUPPORTED": (500, "运行环境不满足要求", False),
    "E_HOST_NOT_LOOPBACK": (403, "仅支持本机回环地址访问", False),
    "E_ORIGIN_REJECTED": (403, "跨源或异常主机请求被拒绝", False),
    "E_PATH_FORBIDDEN": (403, "路径越权访问被拒绝", False),
    "E_PAPER_NOT_READY": (409, "论文尚未就绪，暂不可提问", True),
    "E_BATCH_EMPTY": (400, "批次为空", False),
    "E_NOT_FOUND": (404, "资源不存在", False),
    "E_CONFIRM_REQUIRED": (428, "该操作需要二次确认", False),
    "E_BACKUP_INCOMPATIBLE": (409, "备份版本不兼容或校验失败", False),
    "E_REQUEST_TOO_LARGE": (413, "请求体超出上限", False),
    "E_QA_INPUT": (400, "提问内容或参数不合法", False),
    "E_FIELD_INVALID": (400, "字段格式不合法", False),
    "E_OFFLINE_BLOCKED": (409, "离线开关已开启，禁止外网请求", False),
    "E_RECORD_TRUNCATED": (500, "记录文件末行损坏已截断", False),
}


class AppError(Exception):
    def __init__(self, code, message=None, detail=None, retryable=None, http_status=None):
        spec = ERROR_CODES.get(code)
        if spec is None:
            spec = (500, "服务器内部错误", False)
        self.code = code
        self.http_status = http_status if http_status is not None else spec[0]
        self.message = message if message is not None else spec[1]
        self.retryable = retryable if retryable is not None else spec[2]
        self.detail = detail
        super().__init__(self.message)

    def to_payload(self):
        return {
            "code": self.code,
            "message": self.message,
            "detail": self.detail,
            "retryable": self.retryable,
        }

    @classmethod
    def from_exception(cls, exc):
        if isinstance(exc, AppError):
            return exc
        return cls("E_SERVICE_DOWN", detail=str(exc))


def error_spec(code):
    return ERROR_CODES.get(code)


def map_http_status(code):
    spec = ERROR_CODES.get(code)
    return spec[0] if spec else 500
