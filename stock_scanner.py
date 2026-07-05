#!/usr/bin/env python3
"""
A股高壁垒科技赛道每日选股扫描器
由 GitHub Actions 定时触发（周一至周五 UTC 00:30 = 北京时间 08:30）
"""

import os
import re
import sys
import json
import time
import smtplib
import urllib.request
import urllib.error
from email.mime.text import MIMEText
from email.header import Header
from datetime import datetime, timezone, timedelta
from pathlib import Path


# ============================================================
# 配置区
# ============================================================

# 持仓标的
HOLDINGS = [
    {"name": "工业富联", "code": "601138", "market": "sh", "cost": 66.55, "stop": 61.23, "tp1": 76.53, "tp2": 81.39, "note": "AI服务器全球龙头，Q1净利增长102%"},
    {"name": "光华科技", "code": "002741", "market": "sz", "cost": 33.55, "stop": 30.87, "tp1": 38.58, "tp2": 42.15, "note": "隐患：PE高、内幕交易调查、高管减持"},
]

# 跟踪标的池（从历史推荐提取）
WATCHLIST = [
    {"name": "北方华创", "code": "002371", "market": "sz", "sector": "半导体设备", "buy_low": 775, "buy_high": 816, "stop": 713, "tp1": 920, "tp2": 968, "weight": 10},
    {"name": "中微公司", "code": "688012", "market": "sh", "sector": "半导体设备", "buy_low": 392, "buy_high": 420, "stop": 361, "tp1": 468, "tp2": 500, "weight": 10},
    {"name": "通富微电", "code": "002156", "market": "sz", "sector": "先进封装", "buy_low": 61, "buy_high": 65, "stop": 56, "tp1": 75, "tp2": 82, "weight": 8},
    {"name": "长川科技", "code": "300604", "market": "sz", "sector": "半导体设备", "buy_low": 286, "buy_high": 310, "stop": 263, "tp1": 348, "tp2": 364, "weight": 8},
    {"name": "中际旭创", "code": "300308", "market": "sz", "sector": "AI算力", "buy_low": 1050, "buy_high": 1120, "stop": 967, "tp1": 1242, "tp2": 1368, "weight": 8},
    {"name": "联影医疗", "code": "688271", "market": "sh", "sector": "医疗器械", "buy_low": 100, "buy_high": 107, "stop": 92, "tp1": 118, "tp2": 130, "weight": 8},
    {"name": "英维克", "code": "002837", "market": "sz", "sector": "AI算力(散热)", "buy_low": 68, "buy_high": 72, "stop": 63, "tp1": 82, "tp2": 96, "weight": 5},
    {"name": "华大九天", "code": "301269", "market": "sz", "sector": "EDA/工业软件", "buy_low": 97, "buy_high": 103, "stop": 89, "tp1": 118, "tp2": 135, "weight": 5},
    {"name": "中望软件", "code": "688083", "market": "sh", "sector": "工业软件", "buy_low": 58, "buy_high": 65, "stop": 53, "tp1": 73, "tp2": 85, "weight": 5},
]

SMTP_HOST = "smtp.qq.com"
SMTP_PORT = 465
SMTP_USER = os.environ.get("QQ_EMAIL", "1786158223@qq.com")
SMTP_PASS = os.environ.get("QQ_AUTH_CODE", "")
TO_EMAIL = "1786158223@qq.com"


# ============================================================
# 工具函数
# ============================================================

def fetch_stock_price(code, market):
    """通过东方财富 API 获取最新股价"""
    market_code = "1" if market == "sh" else "0"
    url = f"https://push2.eastmoney.com/api/qt/stock/get?secid={market_code}.{code}&fields=f43,f44,f45,f46,f47,f48,f50,f57,f58,f60,f116,f117,f162,f167,f168,f169,f170,f171"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            if data.get("data"):
                d = data["data"]
                return {
                    "price": d.get("f43", 0) / 100 if d.get("f43") else 0,
                    "high": d.get("f44", 0) / 100 if d.get("f44") else 0,
                    "low": d.get("f45", 0) / 100 if d.get("f45") else 0,
                    "open": d.get("f46", 0) / 100 if d.get("f46") else 0,
                    "change_pct": d.get("f170", 0) / 100 if d.get("f170") else 0,
                    "volume": d.get("f47", 0),
                    "turnover": d.get("f48", 0),
                    "pe": d.get("f162", 0) / 100 if d.get("f162") else 0,
                    "pb": d.get("f167", 0) / 100 if d.get("f167") else 0,
                    "total_mv": d.get("f116", 0),
                    "amount": d.get("f60", 0),
                }
    except Exception as e:
        print(f"  [ERROR] fetch {code}: {e}")
    return None


def fetch_index_price(code, market="sh"):
    """获取指数价格"""
    market_code = "1" if market == "sh" else "0"
    url = f"https://push2.eastmoney.com/api/qt/stock/get?secid={market_code}.{code}&fields=f43,f44,f45,f170"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            if data.get("data"):
                d = data["data"]
                return {"price": d.get("f43", 0) / 100, "change_pct": d.get("f170", 0) / 100 if d.get("f170") else 0}
    except Exception as e:
        print(f"  [ERROR] fetch index {code}: {e}")
    return None


def check_holding_status(holding, price):
    """检查持仓状态"""
    if price is None or price == 0:
        return "❓ 无数据", ""

    pnl_pct = (price - holding["cost"]) / holding["cost"] * 100
    status = ""
    action = ""

    if price <= holding["stop"]:
        status = "🔴 止损触发！"
        action = f"立即卖出！现价{price:.2f}已跌破止损价{holding['stop']:.2f}"
    elif holding["stop"] < price <= holding["stop"] * 1.03:
        status = "⚠️ 接近止损"
        action = f"密切关注，距止损仅{(price-holding['stop'])/holding['stop']*100:.1f}%"
    elif price >= holding["tp1"]:
        status = "🟡 止盈一触发"
        action = f"卖出一半，剩余持仓止损上移到成本价"
    elif price >= holding["tp2"]:
        status = "🟡 止盈二触发"
        action = f"全部卖出，锁定利润"
    else:
        status = "🟢 正常"
        action = "继续持有"

    return status, f"成本{holding['cost']:.2f}元，现价{price:.2f}元，浮{'盈' if pnl_pct>=0 else '亏'}{abs(pnl_pct):.1f}%\n操作：{action}"


# ============================================================
# 报告生成
# ============================================================

def generate_report(stock_data: dict, index_data: dict) -> str:
    """生成完整的选股报告"""
    bj_tz = timezone(timedelta(hours=8))
    now = datetime.now(bj_tz)
    weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()]
    date_str = now.strftime("%Y-%m-%d")

    report = []
    report.append(f"A股高壁垒科技赛道 — {date_str}（{weekday}）操作策略")
    report.append("")

    # ===== 个人持仓 =====
    report.append("===== 个人持仓状态 =====")
    report.append("")
    for h in HOLDINGS:
        key = (h["market"], h["code"])
        d = stock_data.get(key, {})
        price = d.get("price", 0)
        pnl_pct = (price - h["cost"]) / h["cost"] * 100 if price else 0
        status, action = check_holding_status(h, price)

        report.append(f"【{h['name']} {h['code']}】{status}")
        report.append(f"成本 {h['cost']:.2f} 元，现价 {price:.2f} 元，浮{'盈' if pnl_pct>=0 else '亏'} {abs(pnl_pct):.1f}%")
        report.append(f"止损 {h['stop']:.2f} 元（-8%），止盈一 {h['tp1']:.2f} 元，止盈二 {h['tp2']:.2f} 元")
        report.append(h["note"])
        report.append(f"操作：{action}")
        report.append("")

    # ===== 大盘环境 =====
    report.append("===== 大盘环境 =====")
    report.append("")
    hs300 = index_data.get("hs300", {})
    szzs = index_data.get("000001", {})

    hs300_price = hs300.get("price", 0)
    report.append(f"上证指数 {szzs.get('price', '--')}点，沪深300 {hs300_price}点")

    if hs300_price > 4700:
        ma_note = "年线上方偏多"
    elif hs300_price > 4400:
        ma_note = "年线附近震荡"
    else:
        ma_note = "年线下方偏空"
    report.append(f"沪深300处于{ma_note}")

    report.append("核心判断：急跌后缩量企稳，半导体设备有最强基本面支撑，中报行情展开")
    report.append("总仓位控制在60-65%，风格从投机炒作转向业绩驱动")
    report.append("")

    # ===== 推荐标的 =====
    report.append("===== 买入推荐 =====\n")

    # 分优先和可配
    priority_codes = {"002371", "688012", "688271", "688083"}

    report.append("--- 优先标的 ---\n")
    for w in WATCHLIST:
        if w["code"] not in priority_codes:
            continue
        key = (w["market"], w["code"])
        d = stock_data.get(key, {})
        price = d.get("price", 0)

        report.append(f"【{w['name']} {w['code']}】{w['sector']} / 建议仓位{w['weight']}%")
        report.append(f"现价{price:.2f}元，买入区间{w['buy_low']}-{w['buy_high']}元，止损{w['stop']}元，止盈一{w['tp1']}元，止盈二{w['tp2']}元")
        if d:
            report.append(f"PE {d.get('pe', '--')}x, PB {d.get('pb', '--')}x, 市值{d.get('total_mv',0)/1e8:.0f}亿")
        report.append(f"操作：{w['buy_low']}-{w['buy_high']}区间分批建仓，不追高")
        report.append("")

    report.append("--- 可配标的 ---\n")
    for w in WATCHLIST:
        if w["code"] in priority_codes:
            continue
        key = (w["market"], w["code"])
        d = stock_data.get(key, {})
        price = d.get("price", 0)

        report.append(f"【{w['name']} {w['code']}】{w['sector']} / 建议仓位{w['weight']}%")
        report.append(f"现价{price:.2f}元，买入区间{w['buy_low']}-{w['buy_high']}元，止损{w['stop']}元，止盈一{w['tp1']}元，止盈二{w['tp2']}元")
        if d:
            report.append(f"PE {d.get('pe', '--')}x, PB {d.get('pb', '--')}x")
        report.append(f"操作：等回调{w['buy_low']}附近建仓")
        report.append("")

    # ===== 行动清单 =====
    report.append("===== 开盘行动清单 =====")
    report.append("")
    idx = 1
    for h in HOLDINGS:
        key = (h["market"], h["code"])
        d = stock_data.get(key, {})
        price = d.get("price", 0)
        pnl_pct = (price - h["cost"]) / h["cost"] * 100 if price else 0
        if price <= h["stop"]:
            report.append(f"{idx}. 🔴 {h['name']} {h['code']} 已触发止损，立即全仓卖出")
        elif price <= h["stop"] * 1.03:
            report.append(f"{idx}. ⚠️ {h['name']} {h['code']} 接近止损线，挂止损单{h['stop']:.2f}")
        elif price >= h["tp1"]:
            report.append(f"{idx}. 🟡 {h['name']} {h['code']} 触发止盈一，卖出一半")
        else:
            report.append(f"{idx}. {h['name']} {h['code']} 持有不动，止损{h['stop']:.2f}")
        idx += 1

    for w in WATCHLIST:
        if w["code"] in priority_codes:
            report.append(f"{idx}. {w['name']} {w['code']} 挂{w['buy_low']}-{w['buy_high']}限价单建仓{w['weight']}%")
            idx += 1

    report.append(f"{idx}. 总仓位目标60%，保留40%现金")
    report.append("")

    # ===== 仓位分配 =====
    report.append("===== 仓位分配总览 =====")
    report.append("")
    sectors = {}
    for w in WATCHLIST:
        s = w["sector"].split("(")[0]
        sectors[s] = sectors.get(s, 0) + w["weight"]

    for s, w in sectors.items():
        report.append(f"{s}：合计{w}%")
    report.append(f"保留现金：{100 - sum(sectors.values())}%")
    report.append("")
    report.append("本报告由 stock-trader 云端自动化生成")

    return "\n".join(report)


# ============================================================
# 邮件发送
# ============================================================

def send_email(report_text: str):
    """通过QQ邮箱SMTP发送报告"""
    bj_tz = timezone(timedelta(hours=8))
    now = datetime.now(bj_tz)
    weekday = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][now.weekday()]
    date_str = now.strftime("%Y-%m-%d")

    msg = MIMEText(report_text, "plain", "utf-8")
    msg["From"] = SMTP_USER
    msg["To"] = TO_EMAIL
    msg["Subject"] = Header(f"A股选股日报 - {date_str} {weekday}", "utf-8")

    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, [TO_EMAIL], msg.as_string())
        print("邮件发送成功")
        return True
    except Exception as e:
        print(f"邮件发送失败: {e}")
        return False


# ============================================================
# 主流程
# ============================================================

def main():
    print("=" * 60)
    print(f"Stock Scanner 启动 - {datetime.now().isoformat()}")
    print("=" * 60)

    # 判断是否是交易日（周末跳过）
    bj_tz = timezone(timedelta(hours=8))
    now = datetime.now(bj_tz)
    if now.weekday() >= 5:
        print(f"今日是周末（星期{now.weekday()+1}），跳过扫描")
        return

    # Step 1: 获取所有标的股价
    print("\n[Step 1] 获取最新股价...")
    stock_data = {}
    all_stocks = [(h["market"], h["code"]) for h in HOLDINGS]
    all_stocks += [(w["market"], w["code"]) for w in WATCHLIST]

    # 去重
    seen = set()
    unique_stocks = []
    for s in all_stocks:
        if s not in seen:
            seen.add(s)
            unique_stocks.append(s)

    for market, code in unique_stocks:
        price_info = fetch_stock_price(code, market)
        if price_info:
            stock_data[(market, code)] = price_info
            print(f"  {code}: {price_info['price']:.2f}元 (涨跌 {price_info.get('change_pct', 0):+.2f}%)")
        time.sleep(0.3)  # 避免请求过快

    # Step 2: 获取大盘指数
    print("\n[Step 2] 获取大盘指数...")
    index_data = {}
    for code, market in [("000300", "sh"), ("000001", "sh")]:
        idx = fetch_index_price(code, market)
        if idx:
            index_data[code] = idx
            print(f"  {code}: {idx['price']:.2f} ({idx.get('change_pct', 0):+.2f}%)")
        time.sleep(0.2)

    # Step 3: 生成报告
    print("\n[Step 3] 生成报告...")
    report = generate_report(stock_data, index_data)

    # 保存报告到 reports 目录
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    report_path = reports_dir / f"daily_report_{now.strftime('%Y%m%d')}.txt"
    report_path.write_text(report, encoding="utf-8")
    print(f"  报告已保存: {report_path}")

    # Step 4: 发送邮件
    print("\n[Step 4] 发送邮件...")
    send_email(report)

    # 打印报告摘要
    print("\n" + "=" * 60)
    print("扫描完成！报告摘要：")
    print(report[:2000])
    print("=" * 60)


if __name__ == "__main__":
    main()
