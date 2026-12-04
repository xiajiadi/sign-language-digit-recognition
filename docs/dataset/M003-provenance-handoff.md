# M003 数据采集与溯源交付（2026-12-04）

本文件汇总 RUN01–RUN04 的工程记录、统计、校验和交接。替代 PR #8 中单独的 JSON/Python 辅助文件；本次只保留照片目录、完整模板登记表和本 Markdown 三项交付。

## 1. 交付与状态

- [110 张公开照片](../../data/intake/M003/)：按参与者确认的意图数字 0–10 分目录；文件名为唯一临时样本 ID。独立标注未完成，放入 intake 而不是已审核 raw；暂不得训练。
- [完整溯源登记表](M003-provenance-register.xlsx)：沿用 v1.0 五张工作表和 13/13/8 正式字段；111 行原件台账（110 个公开副本、1 个排除原件），1 行推定会次、全部处理日志。原始 SHA-256 与公开副本 SHA-256 分开，公开路径及本人确认数字在 notes 中。原始文件名含精确拍摄时间，公开表用可由受控完整台账解析的逻辑 URI，原件实际相对路径留在本地。无新增正式字段。工作簿继承此前按实际上传模板结构重建的兼容版本，而不是原始模板二进制。
- 真实参与者1人，来源全部确认；本人已分别声明同意训练和公开分发并明确要求本次公开提交。正式授权证据、保留期限、独立专业标注和质量验收尚未核验；不宣称 G1 通过。参与者 ID、批次 ID 和样本 ID 仍是临时编号，后续由组长统一分配。
- 原始照片保留不变；公开照片为派生副本，非原始字节文件。所有原件含 GPS EXIF 标记，公开副本无 EXIF/GPS/XMP，长边不超过1600像素，JPEG quality=92。发现屏幕资料及聊天列表的图片以人工近似多边形遮挡屏幕区域并尽量保护手形；这并非正式数据清洗或独立隐私验收。公开副本供后续审核。

## 2. 处理历史

- RUN01：递归扫描111张 JPEG；Pillow 解码、原图 SHA-256、64-bit dHash（汉明距离 ≤5），没有精确重复组或阈值内近重复对；低清晰度筛查2张（384像素缩小灰度图，拉普拉斯方差阈值20）。7个时间候选段（相邻 EXIF 拍摄间隔 ≥20 秒）；仅启发式，不用于身份识别。与当时 main 716 个原图条目做 Git blob 精确比对，0匹配。
- RUN02：M003 确认本人采集、本人提供、成年；合并为一个推定会次。Agent 观察缩略图与0–10拍摄顺序，110个候选标签，1张无可辨认手形。训练和公开分发本人分别声明同意。
- RUN03：M003 确认全部110个意图标签，明确复核3张7和2张10的拍摄意图；S000011 废片 reject/invalid，原件保留；S000026 数字1较模糊，保留待审核。111个原始哈希复算一致，18条日志。独立标注、核验标签及标注者未填。
- RUN04：按负责人要求补充110张照片和完整工作簿，将杂项统一纳入此文件。公开图去除元数据和可见屏幕内容，保留原始/公开哈希映射；不上传废片、私人聊天记录、授权原件、精确拍摄时间、私密路径、受控证据或缩略图。受控完整原始台账及各轮脚本仍在贡献者本地。

## 3. 实际统计（JSON）

```json
{
  "input_commit": "b729b87147c3d4c7ad12b6bcd93f1fd3bc1e53c5",
  "audit_run": "RUN04",
  "original_count": 111,
  "public_photo_count": 110,
  "excluded": 1,
  "participants": 1,
  "inferred_batches": 1,
  "source_confirmed": 111,
  "participant_confirmed_labels": 110,
  "class_counts": {
    "0": 10,
    "1": 15,
    "2": 10,
    "3": 11,
    "4": 10,
    "5": 8,
    "6": 10,
    "7": 12,
    "8": 7,
    "9": 6,
    "10": 11
  },
  "independent_verified": 0,
  "quality_pending": 110,
  "formal_training_eligible": 0,
  "metadata_removed": 110,
  "screen_masks": 20,
  "original_hashes_rechecked": 111,
  "prior_exact_duplicate_groups": 0,
  "prior_dhash_pairs_le5": 0,
  "processing_log_entries": 21,
  "public_workbook_sha256": "2037f56c7a1f598a99b9609a878e1cc8aa3629fb5acbf49adb131fa413ba96a3",
  "public_image_bytes": 25989157
}
```

类别数量：0=10、1=15、2=10、3=11、4=10、5=8、6=10、7=12、8=7、9=6、10=11，合计110。此处均为本人确认的拍摄意图，并非独立标注真值。

## 4. 复现与校验（嵌入 Python）

依赖 Python、Pillow、openpyxl。将下方代码保存到仓库根目录临时执行（不另存入仓库）。它验证公开副本、工作簿字段、来源、样本关联、标签与质量状态、目录类别、双哈希映射及数量；不能替代原件受控复核。

```python
from pathlib import Path
from collections import Counter
import hashlib, re
from PIL import Image
from openpyxl import load_workbook

root = Path.cwd()
book = load_workbook(root / "docs/dataset/M003-provenance-register.xlsx", read_only=True)
assert book.sheetnames == ["使用说明", "样本台账", "采集批次", "处理日志", "字段规范"]
def rows(name):
    it = iter(book[name].values)
    keys = next(it)
    return [dict(zip(keys, row)) for row in it]
samples = rows("样本台账")
batches = rows("采集批次")
events = rows("处理日志")
assert len(samples) == 111 and len(batches) == 1
assert len({r["sample_id"] for r in samples}) == 111
assert len({r["event_id"] for r in events}) == len(events)
seen, counts = set(), Counter()
for r in samples:
    assert r["batch_id"] == batches[0]["batch_id"]
    assert r["source_status"] == "confirmed"
    assert re.fullmatch(r"[0-9a-f]{64}", r["sha256"])
    if r["quality_status"] == "reject":
        assert r["label_status"] == "invalid"
        continue
    assert r["quality_status"] == r["label_status"] == "pending"
    assert r["label"] is None and r["annotator_id"] is None
    m = re.search(r"公开副本路径=([^；]+)；公开副本 SHA-256=([0-9a-f]{64})", r["notes"])
    assert m
    path = root / m[1]
    assert path.stem == r["sample_id"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == m[2]
    with Image.open(path) as im:
        assert not im.getexif()
        assert max(im.size) <= 1600
        im.load()
    seen.add(path)
    counts[int(path.parent.name)] += 1
assert len(seen) == 110 and len(samples) - len(seen) == 1
assert seen == set((root / "data/intake/M003").rglob("*.jpg"))
assert counts == Counter({0:10,1:15,2:10,3:11,4:10,5:8,6:10,7:12,8:7,9:6,10:11})
print("PASS: 110 public images / 111 ledger rows / 1 excluded; pending independent review")
```

## 5. 后续交接

数据治理角色继续核实授权范围与治理要求，复核所有手形（重点7/10）、画面隐私和质量，统一正式编号，保留父子哈希映射。按真实参与者分区，M003 的所有合格样本进入同一分区。当前没有进行正式划分、增强或训练。
