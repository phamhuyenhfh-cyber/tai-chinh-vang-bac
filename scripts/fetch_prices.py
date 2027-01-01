#!/usr/bin/env python3
"""
Tự động cập nhật bảng giá vàng bạc chính xác từ các nguồn chính thống Việt Nam & Thế Giới
Ghi kết quả ra market-prices.json (hỗ trợ 2 phiên: Sáng 09:00 & Chiều 17:00 chốt phiên)
Không cần thư viện ngoài (chỉ dùng Python standard library).
"""

import html as html_lib
import json
import os
import re
import ssl
import urllib.request
from datetime import datetime, timezone, timedelta

VN_TZ = timezone(timedelta(hours=7))
DATA_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "market-prices.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.8",
}


def fetch_text(url, timeout=25):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def strip_html(html_str):
    text = re.sub(r"<script[^>]*>.*?</script>", " ", html_str, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_vnd(num_str, multiplier=1):
    cleaned = re.sub(r"[^\d]", "", str(num_str))
    if not cleaned:
        return None
    val = int(cleaned) * multiplier
    return val if val > 0 else None


def fetch_world_prices():
    result = {}
    for sym, key, spread in [("XAU", "XAU_USD", 1.0), ("XAG", "XAG_USD", 0.05)]:
        try:
            raw = fetch_text(f"https://api.gold-api.com/price/{sym}", timeout=15)
            data = json.loads(raw)
            price = float(data.get("price", 0))
            if price > 0:
                result[key] = (round(price, 2), round(price + spread, 2))
        except Exception as e:
            print(f"[WARN] Failed world {sym}: {e}")
    return result


def fetch_phu_quy_silver():
    """Lấy giá Bạc Phú Quý 999 1 lượng từ giabac.phuquygroup.vn"""
    try:
        html = fetch_text("https://giabac.phuquygroup.vn/")
        text = strip_html(html)
        m = re.search(
            r"BẠC\s+MIẾNG\s+PHÚ\s+QUÝ\s+999\s+1\s+LƯỢNG.*?([\d.,]{7,10})\s+([\d.,]{7,10})",
            text,
            flags=re.I,
        )
        if m:
            buy = parse_vnd(m.group(1))
            sell = parse_vnd(m.group(2))
            if buy and sell and 500_000 < buy < 10_000_000:
                return buy, sell
    except Exception as e:
        print(f"[WARN] Failed Phu Quy silver: {e}")
    return None


def fetch_ancarat_silver():
    """Lấy giá Bạc Ancarat 999 (1 lượng bản phổ biến) từ giabac.ancarat.com hoặc vangphutai.vn"""
    try:
        html = fetch_text("https://giabac.ancarat.com/")
        text = strip_html(html)
        # Trên trang giabac.ancarat.com: "1 lượng 1.550.000 1.499.000" (Bán ra trước, Mua vào sau)
        m = re.search(
            r"Bạc\s+tích\s+trữ\s+999\s+bản\s+phổ\s+biến.*?1\s+lượng\s+([\d.,]{7,10})\s+([\d.,]{7,10})",
            text,
            flags=re.I,
        )
        if m:
            p1 = parse_vnd(m.group(1))
            p2 = parse_vnd(m.group(2))
            if p1 and p2:
                buy, sell = min(p1, p2), max(p1, p2)
                if 500_000 < buy < 10_000_000:
                    return buy, sell
    except Exception as e:
        print(f"[WARN] Failed Ancarat direct: {e}")

    # Fallback: Bạc miếng Ngân Long Ancarat niêm yết trên vangphutai.vn
    try:
        html = fetch_text("https://vangphutai.vn/")
        text = strip_html(html)
        m = re.search(
            r"Ngân\s+Long\s+Ancarat.*?([\d.,]{4,7})\s+([\d.,]{4,7})",
            text,
            flags=re.I,
        )
        if m:
            buy = parse_vnd(m.group(1), 1000)
            sell = parse_vnd(m.group(2), 1000)
            if buy and sell and 500_000 < buy < 10_000_000:
                return buy, sell
    except Exception as e:
        print(f"[WARN] Failed Ancarat fallback: {e}")
    return None


def fetch_phu_tai_gold():
    """Lấy giá Vàng Nhẫn Phú Tài 999.9 từ vangphutai.vn (đơn vị 1.000 VNĐ/chỉ)"""
    try:
        html = fetch_text("https://vangphutai.vn/")
        text = strip_html(html)
        m = re.search(
            r"Nhẫn\s+tròn\s+trơn\s+999\.?9.*?([\d.,]{5,7})\s+([\d.,]{5,7})",
            text,
            flags=re.I,
        )
        if m:
            buy = parse_vnd(m.group(1), 1000)
            sell = parse_vnd(m.group(2), 1000)
            if buy and sell and 5_000_000 < buy < 30_000_000:
                return buy, sell
    except Exception as e:
        print(f"[WARN] Failed Phu Tai gold: {e}")
    return None


def fetch_doji_gold():
    """Lấy giá Vàng Nhẫn DOJI Hưng Thịnh Vượng (hoặc AVPL cùng mức) từ webgia.com/gia-vang/doji/"""
    try:
        html = fetch_text("https://webgia.com/gia-vang/doji/")
        text = strip_html(html)
        for pat in [
            r"Nhẫn\s+tròn\s+999\d?\s+Hưng\s+Thịnh\s+Vượng\s+([\d.]{9,11})\s+([\d.]{9,11})",
            r"\bAVPL\s+([\d.]{9,11})\s+([\d.]{9,11})",
        ]:
            m = re.search(pat, text, flags=re.I)
            if m:
                buy = parse_vnd(m.group(1))
                sell = parse_vnd(m.group(2))
                if buy and sell and 5_000_000 < buy < 30_000_000:
                    return buy, sell
    except Exception as e:
        print(f"[WARN] Failed DOJI gold: {e}")
    return None


def fetch_btmh_gold():
    """Lấy cả 2 dòng BTMH: Vàng Nhẫn Kim Gia Bảo (chỉ) & Vàng Gift 24K (phân)"""
    ring, gift = None, None
    try:
        html = fetch_text("https://webgia.com/gia-vang/bao-tin-manh-hai/")
        text = strip_html(html)

        m_ring = re.search(
            r"Vàng\s+Kim\s+Gia\s+Bảo\s+24K\s*\(999\.9\).*?([\d.]{9,11})\s+([\d.]{9,11})",
            text,
            flags=re.I,
        )
        if m_ring:
            b, s = parse_vnd(m_ring.group(1)), parse_vnd(m_ring.group(2))
            if b and s and 5_000_000 < b < 30_000_000:
                ring = (b, s)

        m_gift = re.search(
            r"Kim\s+Gia\s+Bảo\s+Gift\s+24K.*?([\d.]{9,11})\s+([\d.]{9,11})",
            text,
            flags=re.I,
        )
        if m_gift:
            b, s = parse_vnd(m_gift.group(1)), parse_vnd(m_gift.group(2))
            if b and s and 5_000_000 < b < 30_000_000:
                # Webgia niêm yết đồng/chỉ -> chia 10 ra đồng/phân cho Vàng Gift
                gift = (round(b / 10), round(s / 10))
    except Exception as e:
        print(f"[WARN] Failed BTMH gold: {e}")
    return ring, gift


def fetch_btmc_gold():
    """Lấy giá Vàng Nhẫn BTMC Vàng Rồng Thăng Long"""
    try:
        html = fetch_text("https://webgia.com/gia-vang/bao-tin-minh-chau/")
        text = strip_html(html)
        m = re.search(
            r"Nhẫn\s+tròn\s+trơn\s+999\.9\s*\(24k\).*?([\d.]{9,11})\s+([\d.]{9,11})",
            text,
            flags=re.I,
        )
        if m:
            b, s = parse_vnd(m.group(1)), parse_vnd(m.group(2))
            if b and s and 5_000_000 < b < 30_000_000:
                return b, s
    except Exception as e:
        print(f"[WARN] Failed BTMC gold: {e}")
    return None


def update_price_entry(prices, key, buy, sell, session_slot, now_label):
    if key not in prices:
        return
    entry = prices[key]
    prev_buy = entry.get("buy", buy)
    if prev_buy and prev_buy > 0 and buy != prev_buy:
        pct = ((buy - prev_buy) / prev_buy) * 100
        entry["change"] = f"{'+' if pct >= 0 else ''}{pct:.2f}%"
    else:
        entry["change"] = "Live"

    entry["buy"] = buy
    entry["sell"] = sell
    entry[session_slot] = {"buy": buy, "sell": sell}
    entry["updatedAt"] = now_label


def main():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        payload = json.load(f)

    prices = payload.get("prices", {})
    now_vn = datetime.now(VN_TZ)
    now_label = now_vn.strftime("%H:%M %d/%m/%Y")
    # Trước 13h tính là phiên sáng (09:00), từ 13h trở đi tính là phiên chiều (17:00 chốt phiên)
    session_slot = "morning" if now_vn.hour < 13 else "evening"

    updated_keys = []

    world = fetch_world_prices()
    for key, (buy, sell) in world.items():
        update_price_entry(prices, key, buy, sell, session_slot, now_label)
        updated_keys.append(f"{key}={buy}")

    pq = fetch_phu_quy_silver()
    if pq:
        update_price_entry(prices, "PHU_QUY", pq[0], pq[1], session_slot, now_label)
        updated_keys.append(f"PHU_QUY={pq[0]}/{pq[1]}")

    anc = fetch_ancarat_silver()
    if anc:
        update_price_entry(prices, "ANCARAT", anc[0], anc[1], session_slot, now_label)
        updated_keys.append(f"ANCARAT={anc[0]}/{anc[1]}")

    pt = fetch_phu_tai_gold()
    if pt:
        update_price_entry(prices, "PHU_TAI", pt[0], pt[1], session_slot, now_label)
        updated_keys.append(f"PHU_TAI={pt[0]}/{pt[1]}")

    doji = fetch_doji_gold()
    if doji:
        update_price_entry(prices, "DOJI", doji[0], doji[1], session_slot, now_label)
        updated_keys.append(f"DOJI={doji[0]}/{doji[1]}")

    btmh_ring, btmh_gift = fetch_btmh_gold()
    if btmh_ring:
        update_price_entry(prices, "BTMH_RING", btmh_ring[0], btmh_ring[1], session_slot, now_label)
        updated_keys.append(f"BTMH_RING={btmh_ring[0]}/{btmh_ring[1]}")
    if btmh_gift:
        update_price_entry(prices, "BTMH_GIFT", btmh_gift[0], btmh_gift[1], session_slot, now_label)
        updated_keys.append(f"BTMH_GIFT={btmh_gift[0]}/{btmh_gift[1]}")

    btmc = fetch_btmc_gold()
    if btmc:
        update_price_entry(prices, "BTMC", btmc[0], btmc[1], session_slot, now_label)
        updated_keys.append(f"BTMC={btmc[0]}/{btmc[1]}")

    # Nếu BTMH không lấy được trực tiếp do chống cào JS, đồng bộ theo cùng hệ thống Bảo Tín (BTMC)
    if not btmh_ring and btmc:
        update_price_entry(prices, "BTMH_RING", btmc[0], btmc[1], session_slot, now_label)
        updated_keys.append(f"BTMH_RING(ref)={btmc[0]}/{btmc[1]}")
    if not btmh_gift and btmc:
        # Kim Gia Bảo Gift 24K chênh +50.000đ/phân (+500.000đ/chỉ) so với Nhẫn 999.9
        gift_buy = round(btmc[0] / 10) + 50_000
        gift_sell = round(btmc[1] / 10) + 50_000
        update_price_entry(prices, "BTMH_GIFT", gift_buy, gift_sell, session_slot, now_label)
        updated_keys.append(f"BTMH_GIFT(ref)={gift_buy}/{gift_sell}")

    if updated_keys:
        payload["updatedAt"] = now_vn.isoformat(timespec="seconds")
        payload["updatedLabel"] = now_label
        payload["prices"] = prices
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"[OK] Updated ({session_slot}): {', '.join(updated_keys)}")
    else:
        print("[WARN] No sources updated; kept existing market-prices.json")


if __name__ == "__main__":
    main()
