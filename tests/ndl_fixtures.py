"""Small synthetic native NDLOCR image outputs; no models or book material."""

import json
from pathlib import Path
from xml.etree import ElementTree as ET


def native(stem, size=(100, 120), lines=None, blocks=()):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    lines = lines if lines is not None else [{"text": "静かな朝だった。", "box": [70, 10, 85, 100]}]
    root = ET.Element("OCRDATASET")
    page = ET.SubElement(root, "PAGE", IMAGENAME=stem.name + ".png", WIDTH=str(size[0]), HEIGHT=str(size[1]))
    textblock = ET.SubElement(page, "TEXTBLOCK", CONF="0.9")
    contents = []
    for index, line in enumerate(lines):
        x, y, right, bottom = line["box"]
        attributes = {"TYPE": line.get("type", "本文"), "X": str(x), "Y": str(y), "WIDTH": str(right-x),
                      "HEIGHT": str(bottom-y), "CONF": "0.99", "STRING": line["text"],
                      "PRED_MARKDOWN": str(line.get("format", 0))}
        if line.get("order") is not None:
            attributes["ORDER"] = str(line["order"])
        ET.SubElement(textblock, "LINE", attributes)
        contents.append({"text": line["text"], "id": index, "isVertical": "true",
                         "boundingBox": [[x,y], [x,bottom], [right,y], [right,bottom]], "confidence": 0.99})
    for block in blocks:
        x, y, right, bottom = block["box"]
        ET.SubElement(page, "BLOCK", TYPE=block["type"], X=str(x), Y=str(y), WIDTH=str(right-x), HEIGHT=str(bottom-y), CONF="0.95")
    Path(f"{stem}.xml").write_bytes(ET.tostring(root, encoding="utf-8"))
    Path(f"{stem}.json").write_text(json.dumps({"contents": [contents], "imginfo": {
        "img_width": size[0], "img_height": size[1], "img_name": stem.name+".png", "img_path": stem.name+".png"}}, ensure_ascii=False), encoding="utf-8")
    Path(f"{stem}.txt").write_text("\n".join(line["text"] for line in lines), encoding="utf-8")
    return stem
