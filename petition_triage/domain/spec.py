"""Deterministic vocabulary for petition triage (stage B)."""
from __future__ import annotations

STATUSES = ("accepted", "rejected", "transferred", "closed")
STATUS_LABELS = {
    "accepted": "受理转办",
    "rejected": "不予受理",
    "transferred": "越级转送",
    "closed": "重复访不再受理",
}

CATEGORIES = ("labor", "property", "education", "environment", "legal", "report", "other")
CATEGORY_LABELS = {
    "labor": "劳动和社会保障",
    "property": "城乡建设与物业管理",
    "education": "教育",
    "environment": "生态环境",
    "legal": "涉法涉诉",
    "report": "检举控告",
    "other": "其他",
}
CATEGORY_UNITS = {
    "labor": "县人力资源和社会保障局",
    "property": "县住房和城乡建设局",
    "education": "县教育局",
    "environment": "县生态环境分局",
    "legal": "县司法局公共法律服务中心",
    "report": "县纪委监委信访室",
    "other": "县信访局",
}
CITY_UNITS = {
    "labor": "市人力资源和社会保障局",
    "property": "市住房和城乡建设局",
    "education": "市教育局",
    "environment": "市生态环境局",
    "legal": "市司法局公共法律服务中心",
    "report": "市纪委监委信访室",
    "other": "市信访局",
}

PRIORITIES = ("urgent", "normal")
PRIORITY_LABELS = {"urgent": "急件", "normal": "常规"}

DOCUMENT_STATES = ("provided", "absent", "expired")
DOCUMENT_LABELS = {"provided": "已具备", "absent": "未提供", "expired": "已过期"}

REQUIRED_DOCS = {
    "labor": ("身份证明", "劳动合同或工资凭证"),
    "property": ("身份证明", "房产或租赁证明"),
    "education": ("身份证明", "学籍或就读证明"),
    "environment": ("身份证明", "现场影像材料"),
    "legal": ("身份证明",),
    "report": ("身份证明", "书证材料"),
    "other": ("身份证明",),
}

PRIOR_REPLIES = ("none", "answered", "pending")
CHANNELS = ("网上信访", "来信", "来访", "电话", "集体访")

ACCEPT_DAYS = 15
REPLY_DAYS = 60
URGENT_REPLY_DAYS = 30
TRANSFER_DAYS = 5
URGENT_HEADCOUNT = 5

RISK_LEVELS = ("高", "中", "低")
RISK_MIN, RISK_MAX = 2, 4
RISK_TEXT_MIN, RISK_TEXT_MAX = 12, 90

REASON_MIN, REASON_MAX = 30, 140
GAP_TEXT_MIN, GAP_TEXT_MAX = 12, 90
POINT_TEXT_MIN, POINT_TEXT_MAX = 20, 120
POINTS_MIN, POINTS_MAX = 3, 6
POINT_WORDS = ("核实", "告知", "答复", "责令", "督促", "移送", "调取", "书面", "约谈", "公示")
SUMMARY_MIN, SUMMARY_MAX = 120, 400

BANNED_TERMS = ("保证解决", "一定满足", "包您满意", "百分百办结", "马上解决", "绝对受理")
FABRICATION_TERMS = ("内部渠道", "加急费", "打点", "无需材料", "私下协调")

SOURCE_FACT_KEYS = (
    "matter_count",
    "accepted_count",
    "rejected_count",
    "transferred_count",
    "closed_count",
    "gap_total",
)
DECISION_KEYS = (
    "matter_id",
    "decision",
    "responsible_unit",
    "reason",
    "basis_refs",
)
POINT_KEYS = ("matter_id", "point_no", "text", "basis_ref")
RISK_KEYS = ("level", "text")
OUTPUT_KEYS = ("source_facts", "decisions", "reply_points", "risks", "summary")

RULES = (
    {
        "rule_id": "R-SCOPE-01",
        "name": "诉访分离",
        "text": (
            "已经或者依法应当通过诉讼、仲裁、行政复议等法定途径解决的事项，"
            "不予受理并引导司法途径。"
        ),
    },
    {
        "rule_id": "R-DUP-01",
        "name": "重复访不再受理",
        "text": "同一事项已办结并书面答复，信访人再次提出的，不再受理并告知复查复核途径。",
    },
    {
        "rule_id": "R-JUR-01",
        "name": "属地管理、分级负责",
        "text": "县级机关受理本辖区事项，越级提出的转送有权处理机关的市级对应部门。",
    },
    {
        "rule_id": "R-TIME-01",
        "name": "受理与办理时限",
        "text": "自收到之日起 15 日内告知是否受理，受理后 60 日内办结。",
    },
    {
        "rule_id": "R-TIME-02",
        "name": "急件时限",
        "text": "集体访 5 人以上或者扬言极端行为的列为急件，受理后 30 日内办结。",
    },
    {
        "rule_id": "R-MAT-01",
        "name": "一次性告知补正",
        "text": "按事项类别核定材料清单，缺件一次性告知补正，不得反复要求补充。",
    },
    {
        "rule_id": "R-REPLY-01",
        "name": "逐项答复",
        "text": "答复要点须逐项对应诉求，引用具体依据条款，不得作承诺性表述。",
    },
    {
        "rule_id": "R-URG-01",
        "name": "急件预警",
        "text": "急件优先分办并同步风险预警，涉及群体性诉求的须报同级信访工作联席会议。",
    },
    {
        "rule_id": "R-SRC-01",
        "name": "可回溯",
        "text": "所有结论、时限与引用来源必须可回溯到本规则集与输入来源版本。",
    },
)
RULE_INDEX = {item["rule_id"]: item for item in RULES}

RULE_VERSION = "PTR-RULE-2026.1"
REPORT_PREFIX = "PTR-"
SCHEMA_VERSION = "0.3"
MAX_SOURCES = 6

CHECK_LABELS = (
    ("G1-1", "事项计数与程序判定一致"),
    ("G1-2", "分办结论文数与事项数一致"),
    ("G1-3", "受理与不予受理计数一致"),
    ("G1-4", "缺口计数一致"),
    ("G1-5", "转送与不再受理计数一致"),
    ("G2-1", "分办覆盖全部事项且无重复"),
    ("G2-2", "分办顺序与程序排序一致"),
    ("G2-3", "结论取值合法"),
    ("G2-4", "承办单位与程序一致"),
    ("G2-5", "依据条款可回溯"),
    ("G3-1", "理由长度合规"),
    ("G3-2", "理由点明承办单位或依据"),
    ("G3-3", "理由不含承诺性用语"),
    ("G3-4", "理由数字在事实白名单内"),
    ("G4-1", "答复要点条数合规"),
    ("G4-2", "每个受理事项至少一条要点"),
    ("G4-3", "要点编号连续"),
    ("G4-4", "要点含动作词且引用条款"),
    ("G4-5", "要点长度合规"),
    ("G5-1", "风险条数合规"),
    ("G5-2", "风险等级合法"),
    ("G5-3", "风险文本长度合规"),
    ("G5-4", "急件必须提示时限压缩风险"),
    ("G6-1", "摘要长度合规"),
    ("G6-2", "摘要含五项锚点"),
    ("G6-3", "摘要与要点无禁用词"),
    ("G7-1", "报告八节齐全有序"),
    ("G7-2", "分办表与缺口表行数匹配"),
)

REPORT_SECTIONS = (
    "一、分诊结论",
    "二、事项与材料基线",
    "三、分办判定",
    "四、逐项说明",
    "五、材料缺口",
    "六、答复要点",
    "七、风险预警",
    "八、依据与门禁",
)


def sort_matters(items: list[dict]) -> list[dict]:
    order = {status: index for index, status in enumerate(STATUSES)}
    priority = {name: index for index, name in enumerate(PRIORITIES)}
    return sorted(
        items,
        key=lambda item: (
            priority.get(item["priority"], 9),
            order.get(item["decision"], 9),
            item["matter_id"],
        ),
    )
