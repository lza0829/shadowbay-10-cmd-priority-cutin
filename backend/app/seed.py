from datetime import datetime, timezone

from app.db import 连接

STUBS = [
    "影子冲突仲裁",
    "指令幂等键",
    "在途超时作废",
    "补投序缺口",
    "凭证宽限期",
    "期望版本钉",
    "上报晚到",
    "多端共册",
    "网关代理转发",
    "离线容量闸",
    "影子部分对齐",
    "轮换双持窗",
    "补投失败隔离",
    "设备吊销涟漪",
    "遥测旁路",
    "指令回执分叉",
    "期望回滚",
    "指纹吊销清单",
    "边缘缓冲溢出",
]

建表 = """
CREATE TABLE IF NOT EXISTS 设备册 (
  设备键 TEXT PRIMARY KEY,
  别名 TEXT NOT NULL,
  在线 TEXT NOT NULL DEFAULT '离线',
  凭证指纹 TEXT NOT NULL,
  入册时 TEXT NOT NULL,
  更新时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 影子台 (
  设备键 TEXT PRIMARY KEY,
  期望载荷 TEXT NOT NULL DEFAULT '{}',
  上报载荷 TEXT NOT NULL DEFAULT '{}',
  对齐态 TEXT NOT NULL DEFAULT '未齐',
  期望版 INTEGER NOT NULL DEFAULT 0,
  上报版 INTEGER NOT NULL DEFAULT 0,
  更新时 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS 指令廊 (
  令号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  动作 TEXT NOT NULL,
  载荷 TEXT NOT NULL DEFAULT '{}',
  状态 TEXT NOT NULL DEFAULT '在途',
  凭证指纹 TEXT NOT NULL DEFAULT '',
  优先级 TEXT NOT NULL DEFAULT '普通',
  下发时 TEXT NOT NULL,
  闭环时 TEXT NOT NULL DEFAULT '',
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 补投条 (
  条号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  令号 TEXT NOT NULL,
  序 INTEGER NOT NULL,
  优先级 TEXT NOT NULL DEFAULT '普通',
  调度序 INTEGER NOT NULL DEFAULT 0,
  状态 TEXT NOT NULL DEFAULT '积压',
  入条时 TEXT NOT NULL,
  补投时 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 凭证轮 (
  轮号 TEXT PRIMARY KEY,
  设备键 TEXT NOT NULL,
  旧指纹 TEXT NOT NULL,
  新指纹 TEXT NOT NULL,
  生效时 TEXT NOT NULL,
  说明 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS 空桩 (
  名 TEXT PRIMARY KEY,
  状态 TEXT NOT NULL DEFAULT '空桩'
);
"""


def 现在() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _有列(c, 表: str, 列: str) -> bool:
    return any(r["name"] == 列 for r in c.execute(f"PRAGMA table_info({表})").fetchall())


def _迁移(c) -> None:
    """旧库补列；调度序回填为入队序，保持既有积压的 FIFO 稳定序。"""
    if not _有列(c, "指令廊", "优先级"):
        c.execute("ALTER TABLE 指令廊 ADD COLUMN 优先级 TEXT NOT NULL DEFAULT '普通'")
    if not _有列(c, "补投条", "优先级"):
        c.execute("ALTER TABLE 补投条 ADD COLUMN 优先级 TEXT NOT NULL DEFAULT '普通'")
    if not _有列(c, "补投条", "调度序"):
        c.execute("ALTER TABLE 补投条 ADD COLUMN 调度序 INTEGER NOT NULL DEFAULT 0")
        c.execute("UPDATE 补投条 SET 调度序=序 WHERE 状态='积压'")
    # 同序不得双令：积压态的入队序与调度序在设备内各唯一。
    c.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS 补投条_入队序唯一 "
        "ON 补投条(设备键, 序) WHERE 状态='积压'"
    )
    c.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS 补投条_调度序唯一 "
        "ON 补投条(设备键, 调度序) WHERE 状态='积压'"
    )


def 初始化库() -> None:
    c = 连接()
    c.executescript(建表)
    _迁移(c)
    c.execute("DELETE FROM 空桩")
    c.executemany("INSERT INTO 空桩(名, 状态) VALUES (?, ?)", [(s, "空桩") for s in STUBS])
    c.commit()
    c.close()
