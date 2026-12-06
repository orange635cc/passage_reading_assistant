"""PDF 解析原因码与内部异常。"""

from infra.errors import AppError

FILE_TYPE = "E_FILE_TYPE"
FILE_SIZE = "E_FILE_SIZE"
NO_TEXT_LAYER = "E_NO_TEXT_LAYER"
TEXT_UNREADABLE = "E_TEXT_UNREADABLE"
PARSE_FAILED = "E_PARSE_FAILED"
PARSE_UNSUPPORTED = "E_PARSE_UNSUPPORTED"
PAGE_LIMIT = "E_FILE_SIZE"

STAGE_CONTAINER = "container"
STAGE_PAGES = "pages"
STAGE_CONTENT = "content"
STAGE_FONT = "font"
STAGE_SEGMENT = "segment"
STAGE_CHECK = "check"


class PdfError(Exception):
    def __init__(self, code, stage, detail=None):
        self.code = code
        self.stage = stage
        self.detail = detail
        super().__init__("{} [{}] {}".format(code, stage, detail or ""))

    def to_app_error(self):
        return AppError(self.code, detail=self.detail)