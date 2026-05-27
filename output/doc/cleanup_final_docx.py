# -*- coding: utf-8 -*-
from pathlib import Path

from docx import Document


DOCX = Path(r"d:\bishe\output\doc\thesis_final_ascii.docx")


def main() -> None:
    doc = Document(str(DOCX))
    replacements = {
        "论文中说明这种策略": "本文说明这种策略",
        "在论文写作中，该图可以和": "该图可与",
        "该图可以回答": "该图用于回应",
        "本文可以回答": "本文能够回应",
    }
    for para in doc.paragraphs:
        text = para.text
        for old, new in replacements.items():
            text = text.replace(old, new)
        if text != para.text:
            para.text = text
    doc.save(str(DOCX))
    print(DOCX)


if __name__ == "__main__":
    main()
