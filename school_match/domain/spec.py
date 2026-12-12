"""Fixed vocabulary, thresholds and gate metadata for school_match."""

from __future__ import annotations

ARTIFACT_KIND = "院校梯度对照方案"
MODEL_TASK = "在硬条件匹配候选中按用户偏好组织冲稳保待确认组合"

TIERS = ("冲", "稳", "保")
EXCLUDED_TIER = "不匹配"

# 分差 = 考生分数 - 院校录取线；分档阈值由程序确定性判定，模型不得改写。
RUSH_FLOOR = -12
STABLE_FLOOR = 0
SAFE_FLOOR = 15

# 问题码：程序先判定，模型必须逐条响应；阻断项必须给出对应说明。
PROBLEMS: dict[str, dict[str, str]] = {
    "B-NO-SAFE": {
        "severity": "阻断",
        "basis": "可报候选中保档为 0，志愿组合没有兜底",
        "require": "在方案中说明保底缺口",
        "token": "保底缺口",
    },
    "B-NO-CANDIDATE": {
        "severity": "阻断",
        "basis": "没有任何院校通过批次、选科、区域与分差硬条件",
        "require": "说明无可报院校并给出调整方向",
        "token": "无可报",
    },
    "B-SOFT-ONLY": {
        "severity": "阻断",
        "basis": "全部可报候选中都存在城市、性质、寄宿或学费偏好冲突",
        "require": "说明偏好冲突未解决",
        "token": "偏好冲突未解决",
    },
    "B-TARGET-FAR": {
        "severity": "阻断",
        "basis": "用户目标院校分差低于冲档下限",
        "require": "说明目标校分差不足",
        "token": "目标校分差不足",
    },
    "B-BATCH-MISS": {
        "severity": "阻断",
        "basis": "有院校因批次不符被剔除",
        "require": "说明目标批次无可报院校",
        "token": "目标批次无可报",
    },
    "R-SMALL-POOL": {
        "severity": "提醒",
        "basis": "可报候选少于 4 所，组合空间偏窄",
        "require": "提示候选偏少",
        "token": "候选偏少",
    },
    "R-TUITION": {
        "severity": "提醒",
        "basis": "存在学费超出预算的候选",
        "require": "提示学费超预算",
        "token": "学费超预算",
    },
    "R-STALE": {
        "severity": "提醒",
        "basis": "存在录取线年份早于本次填报年份",
        "require": "提示数据待更新",
        "token": "数据待更新",
    },
}

LIMITS = {
    "summary_min": 120,
    "summary_max": 400,
    "tiers_min": 3,
    "tiers_max": 12,
    "reason_min": 30,
    "reason_max": 160,
    "combination_min": 3,
    "combination_max": 8,
    "pref_min": 2,
    "pref_max": 6,
    "pref_note_min": 20,
    "pref_note_max": 140,
    "risk_min": 2,
    "risk_max": 4,
    "risk_text_min": 20,
    "risk_text_max": 100,
    "checkpoint_min": 2,
    "checkpoint_max": 4,
    "checkpoint_text_min": 12,
    "checkpoint_text_max": 80,
}

SMALL_POOL = 4
TUITION_KEY = "tuition_max"

CONFIRM_WORDS = (
    "确认",
    "核实",
    "核对",
    "复核",
    "验证",
    "回访",
    "致电",
)

FORBIDDEN_PHRASES = (
    "保证录取",
    "包过",
    "稳上",
    "随便填",
    "不用看分数线",
    "闭眼冲",
    "百分百录取",
    "一定录取",
)

OUTPUT_KEYS = ("summary", "tiers", "combination", "preferences", "risks", "checkpoints")
TIER_KEYS = ("school_id", "tier", "reason")
PREF_KEYS = ("pref", "note")

GATE_CHECKS = 21
SCHEMA_VERSION = "0.2"
