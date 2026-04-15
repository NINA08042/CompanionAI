from pathlib import Path
import re


HAN_PATTERN = re.compile(r"[\u4e00-\u9fff]")

FILES_THAT_SHOULD_BE_ENGLISH_ONLY = [
    Path("/Users/xixi/GitSource/work/backend/app/models/knowledge_document.py"),
    Path("/Users/xixi/GitSource/work/backend/app/schemas/chat.py"),
    Path("/Users/xixi/GitSource/work/backend/app/utils/document_parser.py"),
    Path("/Users/xixi/GitSource/work/backend/app/utils/auth.py"),
    Path("/Users/xixi/GitSource/work/backend/app/utils/cleanup_utils.py"),
    Path("/Users/xixi/GitSource/work/backend/app/utils/logger.py"),
    Path("/Users/xixi/GitSource/work/backend/app/utils/middleware.py"),
    Path("/Users/xixi/GitSource/work/backend/app/services/rag_service.py"),
    Path("/Users/xixi/GitSource/work/backend/app/services/avatar_profiles.py"),
    Path("/Users/xixi/GitSource/work/frontend/static/live2d-core/live2d_js_part2"),
    Path("/Users/xixi/GitSource/work/frontend/static/live2d-core/live2d_js_part3"),
    Path("/Users/xixi/GitSource/work/frontend/static/live2d-core/live2d_js_part4"),
    Path("/Users/xixi/GitSource/work/frontend/static/live2d-core/live2d_js_part5"),
    Path("/Users/xixi/GitSource/work/frontend/static/live2d-core/live2d_js_set.txt"),
]


def test_targeted_source_files_are_english_only():
    offending = []

    for path in FILES_THAT_SHOULD_BE_ENGLISH_ONLY:
        text = path.read_text(encoding="utf-8")
        if HAN_PATTERN.search(text):
            offending.append(str(path))

    assert not offending, f"Chinese text still present in: {offending}"
