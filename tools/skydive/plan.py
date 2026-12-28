"""The original task matrix and the outstanding acquisitions after experiment 02."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from cdxml_om import CDXMLDocument
from tools.build_visual_samples import DEFAULT_OUTPUT_DIR, PROJECT_ROOT, SAMPLE_NAMES
from tools.chemdraw_corpus import load_corpus, prepare_candidates
from tools.skydive.probes import probes

# Freeze the numbering of this pack even as later acquisitions enter the corpus.
BASELINE = {
    "mol-basic-linear": "检查两个节点、单键和右端 OH 标签。",
    "mol-formal-charge-zwitterion": "检查带正电的氮、带负电的氧及其标注。",
    "mol-organic-multi-fragment": "检查三个独立片段及各片段内的键连接。",
    "mol-basic-branched": "检查支链、末端和连接处，留意片段断裂。",
    "mol-hydrogen-modes": "比较两个片段中氢的显示方式，记录氢标签和显式氢键线。",
    "mol-isotope-13c": "检查碳的质量数 13 和相邻键。",
    "mol-nickname-ethyl": "检查 Et 缩写、连接位置和另一个展开结构。",
    "mol-query-atom-element-list": "检查 N/O/S 列表与 NOT 排除列表。",
    "mol-query-atom-wildcard": "检查 X、M、CYC、A 四种标签及连接。",
    "mol-radical-methyl": "检查甲基的自由基点和三个显式氢。",
    "mol-salt-multi-fragment": "检查 Na、Cl 正负电荷和片段间隔。",
    "atom-query": "检查六元环上的 [N,C] 查询标签。",
    "mol1": "检查五元环、负电荷标记及 CH 标签。",
}
VISUAL = (
    "比较 BEFORE 的 C–C 和 AFTER 的 C=C–O，检查标题和箭头。",
    "检查箭头、反应两侧结构、矩形和两种字体。",
    "检查 C–O 和扩展内容是否触发提示。",
    "单独打开新版九点开放曲线，记录曲线显示及有无 vector too long。",
    "记录元素列表和通用列表探针的显示与弹窗。",
    "光谱探针未给出边界框和点间距，记录实际显示或错误。",
    "光谱探针已给出边界框和点间距，对比 D06 的显示或错误。",
)
CHECKLIST = PROJECT_ROOT / "docs/zh-CN/chemdraw-manual-checklist.md"
READ_ONLY = "open-only"
CREATE = "create-save-reopen"

# This is a snapshot, not a queue inferred from the current checkout. A returned
# pack must still be checkable after one of these files enters the corpus.
REMAINING = {
    "N21": "记录键工具的实际名称和重开后的键类型。若只找到芳香环显示选项，记录为 blocked。",
    "N23": "重开后在键属性中核对类型。只看到电荷、没有离子键对象时，记录为 blocked。",
    "N24": "重开后核对连接对象及键类型。记录氢是否显式画出，不凭虚线判断。",
    "N25": "重开后核对参与原子和键属性。如应用仅支持普通键，记录为 blocked。",
    "N37": "用 Table 工具拖出大表格，按需调整行列。重开后在 100% 下逐格读字母，记录有无遮挡。",
    "N45": "用成对括号框选重复单元，在 Bracket Properties 核对 SRU 类型。出现错误即停止。",
    "N46": "用 TLC 工具拖出有两条泳道的板，宽度会影响泳道数。重开后逐一核对两个斑点的位置和标记。",
    "N47": "仅用本项示意数据。若应用只能导入外部数据且无法录入，记录为 blocked，不下载。",
    "N48": "用 BioDraw 工具选取内置形状，重开后核对两端的连接。仅有图形时记录实际情况。",
    "N49": "用 Plasmid Map 建空图，从 Regions 添加区段。重开后核对标记和区段。无需序列。",
}


@dataclass(frozen=True)
class Task:
    id: str
    batch: int
    scenario: str
    checkpoint: str
    input: str = ""
    output: str = ""
    input_sha256: str = ""
    source: str = ""
    source_sha256: str = ""
    fixture_id: str = ""
    candidate_manifest: str = ""
    example: str = ""


@dataclass
class Plan:
    tasks: list[Task]
    files: dict[str, bytes]

    def batches(self) -> dict[int, list[Task]]:
        by_batch: dict[int, list[Task]] = {}
        for task in self.tasks:
            by_batch.setdefault(task.batch, []).append(task)
        return by_batch


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(data: object) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def _sources(plan: Plan) -> None:
    corpus = load_corpus()
    fixtures = {f.file: f for f in corpus.fixtures}
    with TemporaryDirectory() as folder:
        for i, (stem, checkpoint) in enumerate(BASELINE.items(), 1):
            base = "chemdraw/manual/molecules" if stem.startswith("mol-") else "corpus"
            fixture = fixtures[f"tests/fixtures/{base}/{stem}.cdxml"]
            source = PROJECT_ROOT / fixture.file
            zero, moved, metadata = prepare_candidates(corpus, fixture.fixture_id, Path(folder))
            sidecar = f"inputs/pair-{i:02}.candidates.json"
            record = json.loads(metadata.read_bytes())
            save_batch = 1 if i <= 3 else 4 if i <= 8 else 5
            for group, path in (("A", source), ("B", zero), ("C", moved)):
                key = f"{group}{i:02}"
                name = f"inputs/{key}.cdxml"
                data = plan.files[name] = path.read_bytes()
                note = checkpoint
                scenario = READ_ONLY
                if group != "A":
                    candidate = record["candidates"][0 if group == "B" else 1]
                    candidate["file"] = Path(name).name
                    scenario = candidate["scenario"]
                if group == "C":
                    first = CDXMLDocument.from_string(data).pages[0].fragments[0].nodes[0]
                    note += f"节点 {first.id} 已沿横轴移动 +1，位移留待 XML 核对。"
                plan.tasks.append(
                    Task(
                        key,
                        (2 if i <= 7 else 3) if group == "A" else save_batch,
                        scenario,
                        note,
                        name,
                        "" if group == "A" else f"saved/{key}.cdxml",
                        digest(data),
                        fixture.file,
                        fixture.sha256,
                        fixture.fixture_id,
                        "" if group == "A" else sidecar,
                    )
                )
            plan.files[sidecar] = json_bytes(record)


def _acquisitions(plan: Plan) -> None:
    # Consume the maintained checklist, including its exact instructions and filenames.
    drawings = Path(__file__).with_name("drawings.txt").read_text(encoding="utf-8")
    examples = dict(line.split(" ", 1) for line in drawings.splitlines())
    pending: list[tuple[str, str, str, str]] = []
    for line in CHECKLIST.read_text(encoding="utf-8").splitlines():
        if not line.startswith(("| 首批 |", "| 后续 |")):
            continue
        priority, stem, filename, note = (col.strip().strip("`") for col in line[1:-1].split("|"))
        if filename != f"{stem}.cdxml" or not stem.replace("-", "").isalnum():
            raise ValueError(f"invalid checklist case: {stem}")
        if stem not in BASELINE:
            example = examples.pop(stem, "")
            if not example:
                raise ValueError(f"missing drawing example: {stem}")
            pending.append((priority, filename, note, example))
    pending.sort(key=lambda row: row[0] != "首批")
    if examples or len(pending) != 49 or sum(p == "首批" for p, _, _, _ in pending) != 12:
        raise ValueError("v1 checklist changed; review the acquisition batch boundaries")
    for i, (_, filename, note, example) in enumerate(pending, 1):
        batch = 15 + sum(i > end for end in (6, 12, 20, 28, 35, 42))
        plan.tasks.append(
            Task(
                f"N{i:02}",
                batch,
                CREATE,
                note.replace("`", "").replace("；", "。"),
                example=example,
                output=f"collected/{filename}",
                source=CHECKLIST.relative_to(PROJECT_ROOT).as_posix(),
            )
        )


def make_plan() -> Plan:
    plan = Plan([], {})
    _sources(plan)
    for i, (filename, note) in enumerate(zip(SAMPLE_NAMES, VISUAL, strict=True), 1):
        key = f"D{i:02}"
        path = DEFAULT_OUTPUT_DIR / filename
        name = f"inputs/{key}.cdxml"
        data = plan.files[name] = path.read_bytes()
        plan.tasks.append(
            Task(
                key,
                6,
                READ_ONLY,
                note,
                name,
                input_sha256=digest(data),
                source=path.relative_to(PROJECT_ROOT).as_posix(),
                source_sha256=digest(data),
            )
        )
    for key, note, data in probes():
        start, split = {"E": (7, 10), "F": (9, 8), "G": (11, 8), "H": (13, 5)}[key[0]]
        batch = start + (int(key[1:]) > split)
        name = f"inputs/{key}.cdxml"
        plan.files[name] = data
        plan.tasks.append(
            Task(
                key,
                batch,
                "probe-save-reopen",
                note,
                name,
                f"saved/{key}.cdxml",
                digest(data),
                source="tools/skydive/probes.py",
            )
        )
    _acquisitions(plan)
    plan.tasks.sort(key=lambda t: (t.batch, t.id == "D04"))
    targets = {t.output for t in plan.tasks if t.output}
    if len({t.id for t in plan.tasks}) != 155 or len(targets) != 135:
        raise ValueError("duplicate or missing task identifiers or outputs")
    plan.files["manifest.json"] = json_bytes(
        {
            "schema_version": 1,
            "application_evidence": False,
            "tasks": [asdict(task) for task in plan.tasks],
        }
    )
    return plan


def make_followup_plan() -> Plan:
    """Keep the original task IDs, destinations and batches, with new review tips."""
    plan = Plan([], {})
    _acquisitions(plan)
    plan.tasks = [
        replace(t, example=f"{t.example} {REMAINING[t.id]}")
        for t in plan.tasks
        if t.id in REMAINING
    ]
    if [t.id for t in plan.tasks] != list(REMAINING):
        raise ValueError("experiment 03 task list no longer matches the original checklist")
    plan.files["manifest.json"] = json_bytes(
        {
            "schema_version": 1,
            "pack": "experiment-03",
            "application_evidence": False,
            "tasks": [asdict(task) for task in plan.tasks],
        }
    )
    return plan
