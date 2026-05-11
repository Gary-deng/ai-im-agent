"""文档解析：将上传文件提取为纯文本。"""

import os


def parse_document(file_path: str, file_type: str) -> str:
    file_type = file_type.lower().lstrip(".")

    if file_type in ("txt", "md"):
        with open(file_path, encoding="utf-8", errors="replace") as f:
            return f.read()

    if file_type == "pdf":
        try:
            import pdfplumber
            texts = []
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        texts.append(t)
            return "\n\n".join(texts)
        except ImportError:
            raise RuntimeError("解析 PDF 需要安装 pdfplumber：pip install pdfplumber")

    if file_type in ("docx", "doc"):
        try:
            from docx import Document
            doc = Document(file_path)
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except ImportError:
            raise RuntimeError("解析 DOCX 需要安装 python-docx：pip install python-docx")

    raise ValueError(f"不支持的文件类型: {file_type}")
