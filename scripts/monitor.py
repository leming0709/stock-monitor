import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta, date
import yfinance as yf


REGIONAL_INDICES = {
    "JP_KR": [
        {"symbol": "^N225", "name": "日经225"},
        {"symbol": "^KS11", "name": "韩国综合"},
    ],
    "CN": [
        {"symbol": "000001.SS", "name": "上证指数"},
        {"symbol": "399001.SZ", "name": "深圳指数"},
        {"symbol": "399006.SZ", "name": "创业板指"},
        {"symbol": "000688.SS", "name": "科创50"},
    ],
    "US": [
        {"symbol": "^NDX", "name": "纳指100"},
        {"symbol": "^GSPC", "name": "标普500"},
        {"symbol": "^DJI", "name": "道指"},
    ],
}

HOT_UNIVERSE = [
    {"symbol": "7203.T", "name": "丰田汽车", "market": "JP_KR", "subMarket": "日股", "sector": "汽车制造"},
    {"symbol": "6758.T", "name": "索尼集团", "market": "JP_KR", "subMarket": "日股", "sector": "娱乐电子"},
    {"symbol": "9984.T", "name": "软银集团", "market": "JP_KR", "subMarket": "日股", "sector": "AI科技投资"},
    {"symbol": "8035.T", "name": "东京电子", "market": "JP_KR", "subMarket": "日股", "sector": "半导体设备"},
    {"symbol": "005930.KS", "name": "三星电子", "market": "JP_KR", "subMarket": "韩股", "sector": "存储芯片"},
    {"symbol": "373220.KS", "name": "LG新能源", "market": "JP_KR", "subMarket": "韩股", "sector": "动力电池"},
    {"symbol": "005380.KS", "name": "现代汽车", "market": "JP_KR", "subMarket": "韩股", "sector": "汽车制造"},
    {"symbol": "035420.KS", "name": "NAVER", "market": "JP_KR", "subMarket": "韩股", "sector": "韩国互联网"},
    {"symbol": "600519.SS", "name": "贵州茅台", "market": "CN", "subMarket": "A股", "sector": "白酒消费"},
    {"symbol": "601138.SS", "name": "工业富联", "market": "CN", "subMarket": "A股", "sector": "AI服务器"},
    {"symbol": "688256.SS", "name": "寒武纪", "market": "CN", "subMarket": "A股", "sector": "国产AI芯片"},
    {"symbol": "688041.SS", "name": "海光信息", "market": "CN", "subMarket": "A股", "sector": "国产算力"},
    {"symbol": "688012.SS", "name": "中微公司", "market": "CN", "subMarket": "A股", "sector": "半导体设备"},
    {"symbol": "300059.SZ", "name": "东方财富", "market": "CN", "subMarket": "A股", "sector": "互联网券商"},
    {"symbol": "000858.SZ", "name": "五粮液", "market": "CN", "subMarket": "A股", "sector": "白酒消费"},
    {"symbol": "600900.SS", "name": "长江电力", "market": "CN", "subMarket": "A股", "sector": "红利水电"},
    {"symbol": "AAPL", "name": "苹果 Apple", "market": "US", "subMarket": "美股", "sector": "消费电子"},
    {"symbol": "TSLA", "name": "特斯拉 Tesla", "market": "US", "subMarket": "美股", "sector": "智能电车"},
    {"symbol": "MSFT", "name": "微软 Microsoft", "market": "US", "subMarket": "美股", "sector": "AI云计算"},
    {"symbol": "META", "name": "Meta Platforms", "market": "US", "subMarket": "美股", "sector": "数字广告AI"},
    {"symbol": "AMZN", "name": "亚马逊 Amazon", "market": "US", "subMarket": "美股", "sector": "电商与AWS"},
    {"symbol": "AMD", "name": "超威半导体 AMD", "market": "US", "subMarket": "美股", "sector": "AI芯片"},
    {"symbol": "GOOGL", "name": "谷歌 Alphabet", "market": "US", "subMarket": "美股", "sector": "搜索大模型"},
    {"symbol": "AVGO", "name": "博通 Broadcom", "market": "US", "subMarket": "美股", "sector": "ASIC算力"},
]


def detect_currency(sym):
    if sym.endswith((".SS", ".SZ")):
        return "¥"
    if sym.endswith(".HK"):
        return "HK$"
    if sym.endswith(".T"):
        return "JP¥"
    if sym.endswith(".KS"):
        return "₩"
    return "$"


def fetch_regional_indices():
    out = {}
    for region, items in REGIONAL_INDICES.items():
        region_list = []
        for idx in items:
            try:
                df = yf.Ticker(idx["symbol"]).history(period="5d")
                closes = [round(float(x), 2) for x in df["Close"].dropna().tolist()]
                if closes:
                    region_list.append({
                        "symbol": idx["symbol"],
                        "name": idx["name"],
                        "value": closes[-1],
                        "prevClose": closes[-2] if len(closes) >= 2 else closes[-1],
                    })
            except Exception:
                continue
        out[region] = region_list
    return out


def calc_ema_series(values, period):
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1.0 - k))
    return out


def calc_macd(closes):
    if len(closes) < 15:
        return 0.0, 0.0, "平稳"
    ema12 = calc_ema_series(closes, 12)
    ema26 = calc_ema_series(closes, 26)
    dif = [a - b for a, b in zip(ema12, ema26)]
    dea = calc_ema_series(dif, 9)
    hist = [a - b for a, b in zip(dif, dea)]
    h, ph = hist[-1], hist[-2]
    if h > 0 and ph <= 0:
        lbl = "MACD金叉"
    elif h < 0 and h > ph:
        lbl = "绿柱缩短"
    elif h < 0 and ph >= 0:
        lbl = "MACD死叉"
    elif h > 0 and h < ph:
        lbl = "红柱缩短"
    else:
        lbl = "多头柱" if h > 0 else "空头柱"
    return h, ph, lbl


def calc_rsi(closes, period=14):
    if len(closes) < 2:
        return 50.0
    n = min(period, len(closes) - 1)
    gains = 0.0
    losses = 0.0
    for i in range(len(closes) - n, len(closes)):
        diff = closes[i] - closes[i - 1]
        if diff > 0:
            gains += diff
        else:
            losses += abs(diff)
    avg_g = gains / n
    avg_l = losses / n
    if avg_l == 0:
        return 50.0 if avg_g == 0 else 100.0
    return 100.0 - (100.0 / (1.0 + avg_g / avg_l))


def fetch_vix():
    try:
        df = yf.Ticker("^VIX").history(period="5d")
        closes = [round(float(x), 2) for x in df["Close"].dropna().tolist()]
        if closes:
            return {"vix": closes[-1], "vixPrev": closes[-2] if len(closes) >= 2 else closes[-1]}
    except Exception:
        pass
    return {"vix": None, "vixPrev": None}


def fetch_pe_and_earnings(tk):
    pe = None
    earnings_days = None
    try:
        info = tk.info or {}
        val = info.get("forwardPE") or info.get("trailingPE")
        if isinstance(val, (int, float)) and 0 < val < 500:
            pe = round(float(val), 2)
    except Exception:
        pass
    try:
        cal = tk.calendar
        if isinstance(cal, dict) and "Earnings Date" in cal and cal["Earnings Date"]:
            ed = cal["Earnings Date"][0]
            if hasattr(ed, "date"):
                ed = ed.date()
            if isinstance(ed, date):
                delta = (ed - datetime.now(timezone.utc).date()).days
                if 0 <= delta <= 30:
                    earnings_days = int(delta)
    except Exception:
        pass
    return pe, earnings_days



INDUSTRY_UNIVERSES = {'JP_KR': [{'id': 'jpkr_semi', 'name': '半导体与电子', 'desc': '光刻测试设备 · 存储芯片 · 精密元件', 'stocks': [('8035.T', '东京电子', 'JP_KR', '日股', '半导设备'), ('6857.T', '爱德万测试', 'JP_KR', '日股', '测试设备'), ('6146.T', '迪思科', 'JP_KR', '日股', '切割设备'), ('6723.T', '瑞萨电子', 'JP_KR', '日股', '车用芯片'), ('6920.T', '激光科技', 'JP_KR', '日股', '光掩膜检'), ('6981.T', '村田制作所', 'JP_KR', '日股', '被动元件'), ('6971.T', '京瓷', 'JP_KR', '日股', '电子陶瓷'), ('6762.T', 'TDK', 'JP_KR', '日股', '电子元件'), ('6758.T', '索尼集团', 'JP_KR', '日股', '消费电子'), ('6861.T', '基恩士', 'JP_KR', '日股', '工业传感'), ('6501.T', '日立', 'JP_KR', '日股', '电气重工'), ('005930.KS', '三星电子', 'JP_KR', '韩股', '存储代工'), ('000660.KS', 'SK海力士', 'JP_KR', '韩股', 'HBM存储'), ('009150.KS', '三星电机', 'JP_KR', '韩股', '电子基板'), ('006400.KS', '三星SDI', 'JP_KR', '韩股', '动力电池')]}, {'id': 'jpkr_auto', 'name': '汽车与高端制造', 'desc': '日韩整车 · 工业机器人 · 动力电池', 'stocks': [('7203.T', '丰田汽车', 'JP_KR', '日股', '整车制造'), ('7267.T', '本田技研', 'JP_KR', '日股', '整车制造'), ('7201.T', '日产汽车', 'JP_KR', '日股', '整车制造'), ('7269.T', '铃木汽车', 'JP_KR', '日股', '整车制造'), ('7270.T', '斯巴鲁', 'JP_KR', '日股', '整车制造'), ('6902.T', '电装', 'JP_KR', '日股', '汽配龙头'), ('5108.T', '普利司通', 'JP_KR', '日股', '轮胎制造'), ('6954.T', '发那科', 'JP_KR', '日股', '工业机器'), ('6273.T', 'SMC', 'JP_KR', '日股', '气动控制'), ('6367.T', '大金工业', 'JP_KR', '日股', '暖通设备'), ('7011.T', '三菱重工', 'JP_KR', '日股', '防务重工'), ('005380.KS', '现代汽车', 'JP_KR', '韩股', '整车制造'), ('000270.KS', '起亚汽车', 'JP_KR', '韩股', '整车制造'), ('012330.KS', '现代摩比斯', 'JP_KR', '韩股', '汽车部件'), ('373220.KS', 'LG新能源', 'JP_KR', '韩股', '动力电池')]}, {'id': 'jpkr_fin_tech', 'name': '金融商社与消费科技', 'desc': '五大商社 · 银行保险 · 游戏互联网', 'stocks': [('8306.T', '三菱UFJ', 'JP_KR', '日股', '大型银行'), ('8316.T', '三井住友', 'JP_KR', '日股', '大型银行'), ('8411.T', '瑞穗金融', 'JP_KR', '日股', '大型银行'), ('8766.T', '东京海上', 'JP_KR', '日股', '财产保险'), ('8058.T', '三菱商事', 'JP_KR', '日股', '综合商社'), ('8031.T', '三井物产', 'JP_KR', '日股', '综合商社'), ('8001.T', '伊藤忠商事', 'JP_KR', '日股', '综合商社'), ('9984.T', '软银集团', 'JP_KR', '日股', '科技投资'), ('7974.T', '任天堂', 'JP_KR', '日股', '游戏娱乐'), ('9983.T', '迅销(优衣库)', 'JP_KR', '日股', '服饰零售'), ('6098.T', '瑞可利', 'JP_KR', '日股', '人力科技'), ('4519.T', '中外制药', 'JP_KR', '日股', '创新制药'), ('035420.KS', 'NAVER', 'JP_KR', '韩股', '互联网'), ('035720.KS', 'Kakao', 'JP_KR', '韩股', '移动互联'), ('105560.KS', 'KB金融', 'JP_KR', '韩股', '金融集团')]}, {'id': 'jpkr_pharma', 'name': '医药生物与医疗', 'desc': '创新制药 · 医疗器械 · 生物CDMO', 'stocks': [('4502.T', '武田药品', 'JP_KR', '日股', '创新药'), ('4503.T', '安斯泰来', 'JP_KR', '日股', '创新药'), ('4568.T', '第一三共', 'JP_KR', '日股', '创新药'), ('4523.T', '卫材', 'JP_KR', '日股', '创新药'), ('4507.T', '盐野义制药', 'JP_KR', '日股', '创新药'), ('4578.T', '大冢控股', 'JP_KR', '日股', '医药控股'), ('4543.T', '泰尔茂', 'JP_KR', '日股', '医疗器械'), ('7733.T', '奥林巴斯', 'JP_KR', '日股', '医疗器械'), ('7741.T', 'HOYA', 'JP_KR', '日股', '光学医疗'), ('4528.T', '小野药品', 'JP_KR', '日股', '创新药'), ('207940.KS', '三星生物', 'JP_KR', '韩股', '生物制药'), ('068270.KS', 'Celltrion', 'JP_KR', '韩股', '生物制药'), ('000100.KS', '柳韩洋行', 'JP_KR', '韩股', '综合制药'), ('128940.KS', '韩美药品', 'JP_KR', '韩股', '创新药'), ('326030.KS', 'SK生物制药', 'JP_KR', '韩股', '生物制药')]}, {'id': 'jpkr_energy_mat', 'name': '能源化工与材料', 'desc': '半导体材料 · 钢铁冶炼 · 油气炼化', 'stocks': [('4063.T', '信越化学', 'JP_KR', '日股', '精细化工'), ('4188.T', '三菱化学', 'JP_KR', '日股', '综合化工'), ('3407.T', '旭化成', 'JP_KR', '日股', '综合化工'), ('3402.T', '东丽', 'JP_KR', '日股', '化学纤维'), ('5401.T', '日本制铁', 'JP_KR', '日股', '钢铁冶炼'), ('5411.T', 'JFE控股', 'JP_KR', '日股', '钢铁冶炼'), ('5020.T', 'ENEOS控股', 'JP_KR', '日股', '炼油化工'), ('1605.T', 'INPEX', 'JP_KR', '日股', '油气开采'), ('5713.T', '住友金属矿山', 'JP_KR', '日股', '有色金属'), ('5802.T', '住友电工', 'JP_KR', '日股', '电线电缆'), ('051910.KS', 'LG化学', 'JP_KR', '韩股', '综合化工'), ('005490.KS', 'POSCO控股', 'JP_KR', '韩股', '钢铁冶炼'), ('010130.KS', '高丽锌业', 'JP_KR', '韩股', '有色金属'), ('096770.KS', 'SK创新', 'JP_KR', '韩股', '炼油化工'), ('010950.KS', 'S-Oil', 'JP_KR', '韩股', '炼油化工')]}, {'id': 'jpkr_telecom_cons', 'name': '通信航运与消费零售', 'desc': '电信运营 · 远洋航运 · 美妆零售', 'stocks': [('9432.T', 'NTT', 'JP_KR', '日股', '电信运营'), ('9433.T', 'KDDI', 'JP_KR', '日股', '电信运营'), ('9434.T', '软银电信', 'JP_KR', '日股', '电信运营'), ('9101.T', '日本邮船', 'JP_KR', '日股', '远洋航运'), ('9104.T', '商船三井', 'JP_KR', '日股', '远洋航运'), ('9107.T', '川崎汽船', 'JP_KR', '日股', '远洋航运'), ('9020.T', '东日本旅客铁道', 'JP_KR', '日股', '铁路运输'), ('3382.T', '7&I控股', 'JP_KR', '日股', '综合零售'), ('2914.T', '日本烟草', 'JP_KR', '日股', '烟草消费'), ('4911.T', '资生堂', 'JP_KR', '日股', '美妆个护'), ('4452.T', '花王', 'JP_KR', '日股', '日化消费'), ('2802.T', '味之素', 'JP_KR', '日股', '食品调味'), ('017670.KS', 'SK电讯', 'JP_KR', '韩股', '电信运营'), ('030200.KS', 'KT电信', 'JP_KR', '韩股', '电信运营'), ('011200.KS', 'HMM航运', 'JP_KR', '韩股', '远洋航运')]}], 'CN': [{'id': 'cn_tech', 'name': '科技与半导体', 'desc': '国产算力 · 晶圆设备 · 光模块AI硬件', 'stocks': [('688981.SS', '中芯国际', 'CN', 'A股', '晶圆代工'), ('688256.SS', '寒武纪', 'CN', 'A股', 'AI芯片'), ('688041.SS', '海光信息', 'CN', 'A股', '算力芯片'), ('002371.SZ', '北方华创', 'CN', 'A股', '半导设备'), ('688012.SS', '中微公司', 'CN', 'A股', '刻蚀设备'), ('603501.SS', '韦尔股份', 'CN', 'A股', '芯片设计'), ('603986.SS', '兆易创新', 'CN', 'A股', '存储芯片'), ('601138.SS', '工业富联', 'CN', 'A股', 'AI服务器'), ('002475.SZ', '立讯精密', 'CN', 'A股', '消费电子'), ('300308.SZ', '中际旭创', 'CN', 'A股', '光模块'), ('300502.SZ', '新易盛', 'CN', 'A股', '光模块'), ('002230.SZ', '科大讯飞', 'CN', 'A股', '人工智能'), ('688111.SS', '金山办公', 'CN', 'A股', '办公软件'), ('688008.SS', '澜起科技', 'CN', 'A股', '接口芯片'), ('002463.SZ', '沪电股份', 'CN', 'A股', 'PCB')]}, {'id': 'cn_newenergy', 'name': '新能源与高端制造', 'desc': '锂电光伏 · 智能汽车 · 家电工控', 'stocks': [('300750.SZ', '宁德时代', 'CN', 'A股', '动力电池'), ('002594.SZ', '比亚迪', 'CN', 'A股', '新能源车'), ('300274.SZ', '阳光电源', 'CN', 'A股', '光伏逆变'), ('601012.SS', '隆基绿能', 'CN', 'A股', '光伏组件'), ('600438.SS', '通威股份', 'CN', 'A股', '硅料电池'), ('300014.SZ', '亿纬锂能', 'CN', 'A股', '锂电池'), ('300124.SZ', '汇川技术', 'CN', 'A股', '工控自动'), ('601127.SS', '赛力斯', 'CN', 'A股', '智能汽车'), ('601633.SS', '长城汽车', 'CN', 'A股', '整车制造'), ('000625.SZ', '长安汽车', 'CN', 'A股', '整车制造'), ('300760.SZ', '迈瑞医疗', 'CN', 'A股', '医疗器械'), ('000333.SZ', '美的集团', 'CN', 'A股', '白色家电'), ('000651.SZ', '格力电器', 'CN', 'A股', '白色家电'), ('600690.SS', '海尔智家', 'CN', 'A股', '白色家电'), ('600031.SS', '三一重工', 'CN', 'A股', '工程机械')]}, {'id': 'cn_fin_cons', 'name': '金融消费与红利央企', 'desc': '白酒乳业 · 银行券商 · 水电油气', 'stocks': [('600519.SS', '贵州茅台', 'CN', 'A股', '白酒'), ('000858.SZ', '五粮液', 'CN', 'A股', '白酒'), ('000568.SZ', '泸州老窖', 'CN', 'A股', '白酒'), ('600809.SS', '山西汾酒', 'CN', 'A股', '白酒'), ('600887.SS', '伊利股份', 'CN', 'A股', '乳制品'), ('600036.SS', '招商银行', 'CN', 'A股', '股份银行'), ('601398.SS', '工商银行', 'CN', 'A股', '国有银行'), ('601288.SS', '农业银行', 'CN', 'A股', '国有银行'), ('601318.SS', '中国平安', 'CN', 'A股', '综合保险'), ('600030.SS', '中信证券', 'CN', 'A股', '券商'), ('300059.SZ', '东方财富', 'CN', 'A股', '互联券商'), ('600900.SS', '长江电力', 'CN', 'A股', '水电公用'), ('600941.SS', '中国移动', 'CN', 'A股', '电信运营'), ('600938.SS', '中国海油', 'CN', 'A股', '油气开采'), ('601899.SS', '紫金矿业', 'CN', 'A股', '有色金属')]}, {'id': 'cn_pharma', 'name': '医药生物与创新药', 'desc': '创新药CXO · 品牌中药 · 医疗器械', 'stocks': [('600276.SS', '恒瑞医药', 'CN', 'A股', '创新药'), ('603259.SS', '药明康德', 'CN', 'A股', 'CXO'), ('300015.SZ', '爱尔眼科', 'CN', 'A股', '医疗服务'), ('600436.SS', '片仔癀', 'CN', 'A股', '中药'), ('000538.SZ', '云南白药', 'CN', 'A股', '中药'), ('300122.SZ', '智飞生物', 'CN', 'A股', '疫苗'), ('688271.SS', '联影医疗', 'CN', 'A股', '医疗器械'), ('600196.SS', '复星医药', 'CN', 'A股', '综合医药'), ('000661.SZ', '长春高新', 'CN', 'A股', '生物制品'), ('000963.SZ', '华东医药', 'CN', 'A股', '综合医药'), ('002007.SZ', '华兰生物', 'CN', 'A股', '血液制品'), ('300347.SZ', '泰格医药', 'CN', 'A股', 'CXO'), ('600085.SS', '同仁堂', 'CN', 'A股', '中药'), ('688235.SS', '百济神州', 'CN', 'A股', '创新药'), ('300896.SZ', '爱美客', 'CN', 'A股', '医美')]}, {'id': 'cn_defense', 'name': '军工航天与低空经济', 'desc': '航空装备 · 船舶卫星 · 无人机航电', 'stocks': [('600760.SS', '中航沈飞', 'CN', 'A股', '航空装备'), ('600893.SS', '航发动力', 'CN', 'A股', '航空动力'), ('000768.SZ', '中航西飞', 'CN', 'A股', '航空装备'), ('002179.SZ', '中航光电', 'CN', 'A股', '军工电子'), ('600150.SS', '中国船舶', 'CN', 'A股', '船舶制造'), ('600685.SS', '中船防务', 'CN', 'A股', '船舶制造'), ('600038.SS', '中直股份', 'CN', 'A股', '低空经济'), ('600372.SS', '中航机载', 'CN', 'A股', '航电系统'), ('000733.SZ', '振华科技', 'CN', 'A股', '军工电子'), ('600118.SS', '中国卫星', 'CN', 'A股', '航天卫星'), ('600879.SS', '航天电子', 'CN', 'A股', '航天电子'), ('688297.SS', '中无人机', 'CN', 'A股', '无人机'), ('002025.SZ', '航天电器', 'CN', 'A股', '航天电子'), ('600967.SS', '内蒙一机', 'CN', 'A股', '地面兵装'), ('000519.SZ', '中兵红箭', 'CN', 'A股', '地面兵装')]}, {'id': 'cn_resources', 'name': '有色金属与周期能源', 'desc': '煤炭油气 · 黄金铜铝 · 稀土锂矿', 'stocks': [('601088.SS', '中国神华', 'CN', 'A股', '煤炭'), ('601857.SS', '中国石油', 'CN', 'A股', '石油石化'), ('600028.SS', '中国石化', 'CN', 'A股', '石油石化'), ('601225.SS', '陕西煤业', 'CN', 'A股', '煤炭'), ('600188.SS', '兖矿能源', 'CN', 'A股', '煤炭'), ('603993.SS', '洛阳钼业', 'CN', 'A股', '铜钼矿业'), ('600547.SS', '山东黄金', 'CN', 'A股', '黄金'), ('600489.SS', '中金黄金', 'CN', 'A股', '黄金'), ('601600.SS', '中国铝业', 'CN', 'A股', '铝业'), ('600362.SS', '江西铜业', 'CN', 'A股', '铜业'), ('600111.SS', '北方稀土', 'CN', 'A股', '稀土'), ('002460.SZ', '赣锋锂业', 'CN', 'A股', '锂矿'), ('002466.SZ', '天齐锂业', 'CN', 'A股', '锂矿'), ('600309.SS', '万华化学', 'CN', 'A股', '化工'), ('600019.SS', '宝钢股份', 'CN', 'A股', '钢铁')]}], 'US': [{'id': 'us_ai_tech', 'name': 'AI芯片与科技巨头', 'desc': '算力GPU · 半导体设备 · 科技七巨头', 'stocks': [('NVDA', '英伟达', 'US', '美股', 'AI芯片'), ('AAPL', '苹果', 'US', '美股', '消费电子'), ('MSFT', '微软', 'US', '美股', '云计算'), ('GOOGL', '谷歌', 'US', '美股', '搜索广告'), ('AMZN', '亚马逊', 'US', '美股', '电商与云'), ('META', 'Meta', 'US', '美股', '社交广告'), ('AVGO', '博通', 'US', '美股', 'AI芯片'), ('AMD', '超威半导体', 'US', '美股', 'AI芯片'), ('TSM', '台积电', 'US', '美股', '晶圆代工'), ('ASML', '阿斯麦', 'US', '美股', '光刻设备'), ('QCOM', '高通', 'US', '美股', '通信芯片'), ('MU', '美光科技', 'US', '美股', '存储芯片'), ('ARM', 'Arm', 'US', '美股', '芯片架构'), ('PLTR', 'Palantir', 'US', '美股', 'AI软件'), ('ORCL', '甲骨文', 'US', '美股', '云数据库')]}, {'id': 'us_cloud_ev', 'name': '软件云端与新能源车', 'desc': 'SaaS网安 · 电动车出行 · 加密生态', 'stocks': [('TSLA', '特斯拉', 'US', '美股', '新能源车'), ('NFLX', '奈飞', 'US', '美股', '流媒体'), ('CRM', '赛富时', 'US', '美股', '企业软件'), ('NOW', 'ServiceNow', 'US', '美股', '工作流云'), ('ADBE', 'Adobe', 'US', '美股', '创意软件'), ('CRWD', 'CrowdStrike', 'US', '美股', '网络安全'), ('PANW', 'Palo Alto', 'US', '美股', '网络安全'), ('SNOW', 'Snowflake', 'US', '美股', '数据云'), ('APP', 'AppLovin', 'US', '美股', '广告科技'), ('SHOP', 'Shopify', 'US', '美股', '电商软件'), ('UBER', '优步', 'US', '美股', '出行平台'), ('SPOT', 'Spotify', 'US', '美股', '音频流媒'), ('COIN', 'Coinbase', 'US', '美股', '加密交易'), ('MSTR', 'Strategy', 'US', '美股', '比特币股'), ('RIVN', 'Rivian', 'US', '美股', '新能源车')]}, {'id': 'us_fin_health', 'name': '金融医疗与消费红利', 'desc': '投行支付 · 创新医药 · 必选消费能源', 'stocks': [('BRK.B', '伯克希尔', 'US', '美股', '综合金融'), ('JPM', '摩根大通', 'US', '美股', '商业银行'), ('V', 'Visa', 'US', '美股', '支付网络'), ('MA', '万事达', 'US', '美股', '支付网络'), ('GS', '高盛', 'US', '美股', '投资银行'), ('BAC', '美国银行', 'US', '美股', '商业银行'), ('LLY', '礼来', 'US', '美股', '创新药'), ('UNH', '联合健康', 'US', '美股', '医疗保险'), ('JNJ', '强生', 'US', '美股', '医药器械'), ('ABBV', '艾伯维', 'US', '美股', '生物制药'), ('WMT', '沃尔玛', 'US', '美股', '连锁零售'), ('COST', '开市客', 'US', '美股', '会员仓储'), ('KO', '可口可乐', 'US', '美股', '饮料消费'), ('MCD', '麦当劳', 'US', '美股', '快餐连锁'), ('XOM', '埃克森美孚', 'US', '美股', '综合油气')]}, {'id': 'us_industrial', 'name': '航空军工与工业基建', 'desc': '航空防务 · 工程机械 · 电力轨交', 'stocks': [('GE', 'GE航空', 'US', '美股', '航空航天'), ('RTX', '雷神技术', 'US', '美股', '军工国防'), ('LMT', '洛克希德马丁', 'US', '美股', '军工国防'), ('BA', '波音', 'US', '美股', '航空航天'), ('CAT', '卡特彼勒', 'US', '美股', '工程机械'), ('DE', '迪尔', 'US', '美股', '农机装备'), ('HON', '霍尼韦尔', 'US', '美股', '工业集团'), ('UNP', '联合太平洋', 'US', '美股', '铁路运输'), ('UPS', '联合包裹', 'US', '美股', '物流快递'), ('ETN', '伊顿', 'US', '美股', '电气设备'), ('NOC', '诺斯罗普', 'US', '美股', '军工国防'), ('GD', '通用动力', 'US', '美股', '军工国防'), ('GEV', 'GE Vernova', 'US', '美股', '电力设备'), ('PH', '派克汉尼汾', 'US', '美股', '运动控制'), ('URI', '联合租赁', 'US', '美股', '设备租赁')]}, {'id': 'us_energy_mat', 'name': '能源电力与大宗资源', 'desc': '油气巨头 · 核电AI供电 · 金铜矿产', 'stocks': [('CVX', '雪佛龙', 'US', '美股', '油气巨头'), ('COP', '康菲石油', 'US', '美股', '油气勘探'), ('SLB', '斯伦贝谢', 'US', '美股', '油服设备'), ('EOG', 'EOG能源', 'US', '美股', '油气勘探'), ('OXY', '西方石油', 'US', '美股', '油气勘探'), ('NEE', '纪源电力', 'US', '美股', '电力公用'), ('CEG', '星座能源', 'US', '美股', '核电能源'), ('VST', 'Vistra能源', 'US', '美股', '发电电力'), ('SO', '南方电力', 'US', '美股', '电力公用'), ('DUK', '杜克能源', 'US', '美股', '电力公用'), ('FCX', '自由港麦克莫兰', 'US', '美股', '铜矿资源'), ('NEM', '纽蒙特矿业', 'US', '美股', '黄金矿业'), ('LIN', '林德气体', 'US', '美股', '工业气体'), ('SCCO', '南方铜业', 'US', '美股', '铜矿资源'), ('XOM', '埃克森美孚', 'US', '美股', '油气巨头')]}, {'id': 'us_consumer_media', 'name': '消费品牌与传媒娱乐', 'desc': '品牌零售 · 餐饮酒店 · 文旅传媒', 'stocks': [('DIS', '迪士尼', 'US', '美股', '影视娱乐'), ('NKE', '耐克', 'US', '美股', '运动服饰'), ('SBUX', '星巴克', 'US', '美股', '连锁餐饮'), ('HD', '家得宝', 'US', '美股', '家居建材'), ('LOW', '劳氏', 'US', '美股', '家居建材'), ('PG', '宝洁', 'US', '美股', '日用消费'), ('PEP', '百事可乐', 'US', '美股', '饮料零食'), ('PM', '菲利普莫里斯', 'US', '美股', '烟草制品'), ('BKNG', 'Booking', 'US', '美股', '在线旅游'), ('ABNB', '爱彼迎', 'US', '美股', '共享住宿'), ('CMG', '奇波雷', 'US', '美股', '连锁餐饮'), ('LULU', 'Lululemon', 'US', '美股', '运动服饰'), ('TJX', 'TJX集团', 'US', '美股', '折扣零售'), ('MAR', '万豪国际', 'US', '美股', '酒店集团'), ('RCL', '皇家加勒比', 'US', '美股', '邮轮旅游')]}]}


def _extract_metrics_from_df(df):
    if df is None or df.empty or "Close" not in df:
        return None
    closes_s = df["Close"].dropna()
    if len(closes_s) < 2:
        return None
    closes = [round(float(x), 2) for x in closes_s.tolist()]
    price = closes[-1]
    prev_close = closes[-2]
    history_30 = closes[-30:]
    ma60 = round(sum(closes[-60:]) / min(60, len(closes)), 2)
    ma200 = round(sum(closes[-200:]) / min(200, len(closes)), 2)
    low52 = round(min(closes), 2)
    high52 = round(max(closes), 2)
    vol_ratio = None
    if "Volume" in df:
        vols = [float(v) for v in df["Volume"].dropna().tolist() if float(v) > 0]
        if len(vols) >= 6:
            prior = vols[-21:-1] if len(vols) >= 21 else vols[:-1]
            avg_v = sum(prior) / len(prior) if prior else 0
            if avg_v > 0:
                vol_ratio = round(vols[-1] / avg_v, 2)
    return {
        "price": price,
        "prevClose": prev_close,
        "history": history_30,
        "ma60": ma60,
        "ma200": ma200,
        "low52": low52,
        "high52": high52,
        "volRatio": vol_ratio,
    }


def batch_fetch_full_metrics(symbols):
    unique_syms = list(dict.fromkeys(symbols))
    cache = {}
    chunk_size = 40
    for i in range(0, len(unique_syms), chunk_size):
        chunk = unique_syms[i:i + chunk_size]
        try:
            data = yf.download(
                chunk,
                period="1y",
                group_by="ticker",
                threads=True,
                progress=False,
                auto_adjust=False,
            )
            if data is None or data.empty:
                continue
            if len(chunk) == 1:
                m = _extract_metrics_from_df(data)
                if m:
                    cache[chunk[0]] = m
            else:
                top_cols = set(data.columns.get_level_values(0)) if hasattr(data.columns, "levels") else set()
                for sym in chunk:
                    if sym in top_cols:
                        m = _extract_metrics_from_df(data[sym])
                        if m:
                            cache[sym] = m
        except Exception as e:
            print(f"[WARN] batch download chunk {i} failed: {e}")
    # Fallback for any missed symbol
    for sym in unique_syms:
        if sym not in cache:
            try:
                df = yf.Ticker(sym).history(period="1y")
                m = _extract_metrics_from_df(df)
                if m:
                    cache[sym] = m
            except Exception as e:
                print(f"[WARN] fallback fetch {sym} failed: {e}")
    return cache


_SHARED_METRICS_CACHE = None


def _get_shared_metrics_cache():
    global _SHARED_METRICS_CACHE
    if _SHARED_METRICS_CACHE is None:
        all_syms = [item["symbol"] for item in HOT_UNIVERSE]
        for inds in INDUSTRY_UNIVERSES.values():
            for ind in inds:
                for st in ind["stocks"]:
                    all_syms.append(st[0])
        _SHARED_METRICS_CACHE = batch_fetch_full_metrics(all_syms)
    return _SHARED_METRICS_CACHE


def fetch_industry_stocks():
    cache = _get_shared_metrics_cache()
    result = {}
    for region, inds in INDUSTRY_UNIVERSES.items():
        result[region] = []
        for ind in inds:
            out_stocks = []
            for symbol, name, market, sub_market, sector in ind["stocks"]:
                m = cache.get(symbol)
                if not m:
                    continue
                out_stocks.append({
                    "symbol": symbol,
                    "name": name,
                    "market": market,
                    "subMarket": sub_market,
                    "currency": detect_currency(symbol),
                    "price": m["price"],
                    "prevClose": m["prevClose"],
                    "history": m["history"],
                    "ma60": m["ma60"],
                    "ma200": m["ma200"],
                    "low52": m["low52"],
                    "high52": m["high52"],
                    "volRatio": m["volRatio"],
                    "pe": None,
                    "sector": sector,
                })
            result[region].append({
                "id": ind["id"],
                "name": ind["name"],
                "desc": ind["desc"],
                "stocks": out_stocks,
            })
    return result


def fetch_hot_stocks():
    cache = _get_shared_metrics_cache()
    out = []
    for item in HOT_UNIVERSE:
        sym = item["symbol"]
        m = cache.get(sym)
        if not m:
            continue
        out.append({
            "symbol": sym,
            "name": item["name"],
            "market": item["market"],
            "subMarket": item["subMarket"],
            "currency": detect_currency(sym),
            "price": m["price"],
            "prevClose": m["prevClose"],
            "history": m["history"],
            "ma60": m["ma60"],
            "ma200": m["ma200"],
            "low52": m["low52"],
            "high52": m["high52"],
            "volRatio": m["volRatio"],
            "pe": None,
            "sector": item["sector"],
        })
    return out


def classify_sentiment(title):
    t = title.lower()
    if any(k in t for k in ["大涨", "新高", "突破", "利好", "超预期", "增持", "反弹", "surge", "rally", "beats", "jump"]):
        return "利多"
    if any(k in t for k in ["大跌", "暴跌", "下调", "制裁", "管制", "警告", "承压", "回落", "tumble", "drop", "cut", "fall", "risk"]):
        return "风险"
    return "中性"


def fetch_rss_news(url, category, limit=3):
    items = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        for idx, node in enumerate(root.findall(".//item")[:limit]):
            title = (node.findtext("title") or "").strip()
            link = (node.findtext("link") or "").strip()
            pub = (node.findtext("pubDate") or "").strip()
            desc = re.sub(r"<[^>]+>", "", (node.findtext("description") or "")).strip()
            source = "财经快讯"
            src_el = node.find("source")
            if src_el is not None and src_el.text:
                source = src_el.text.strip()
            elif " - " in title:
                parts = title.rsplit(" - ", 1)
                title, source = parts[0].strip(), parts[1].strip()
            if not title:
                continue
            time_label = pub[:16] if pub else datetime.now(timezone(timedelta(hours=8))).strftime("%m-%d %H:%M")
            items.append({
                "id": f"rss_{category}_{idx}",
                "time": time_label,
                "source": source[:18],
                "category": category,
                "sentiment": classify_sentiment(title),
                "title": title,
                "summary": (desc[:120] + "…") if len(desc) > 120 else (desc or "点击阅读原文查看完整行情动态与市场解读。"),
                "tickers": [],
                "url": link,
            })
    except Exception:
        pass
    return items


def fetch_market_news():
    feeds = [
        ("https://news.google.com/rss/search?q=A%E8%82%A1+%E8%A1%8C%E6%83%85+%E7%83%AD%E7%82%B9&hl=zh-CN&gl=CN&ceid=CN:zh-Hans", "A股动态", 3),
        ("https://news.google.com/rss/search?q=%E7%BE%8E%E8%82%A1+%E7%BA%B3%E6%8C%87+%E8%8B%B1%E4%BC%9F%E8%BE%BE&hl=zh-CN&gl=CN&ceid=CN:zh-Hans", "美股宏观", 3),
        ("https://news.google.com/rss/search?q=AI%E8%8A%AF%E7%89%87+%E5%8D%8A%E5%AF%BC%E4%BD%93+%E7%AE%97%E5%8A%9B&hl=zh-CN&gl=CN&ceid=CN:zh-Hans", "科技AI", 2),
        ("https://news.google.com/rss/search?q=%E9%BB%84%E9%87%91+%E5%8E%9F%E6%B2%B9+%E7%BE%8E%E5%80%BA&hl=zh-CN&gl=CN&ceid=CN:zh-Hans", "商品汇率", 2),
    ]
    news = []
    seen = set()
    for url, cat, lim in feeds:
        for item in fetch_rss_news(url, cat, lim):
            key = item["title"][:24]
            if key not in seen:
                seen.add(key)
                news.append(item)
    return news[:10]


def score_stock_v2(item, price, prev_close, hist30, ma60, ma200, low52, high52, vol_ratio, earnings_days, rules):
    ma20 = sum(hist30[-20:]) / len(hist30[-20:]) if hist30 else price
    rsi = calc_rsi(hist30, 14)
    macd_h, macd_ph, macd_lbl = calc_macd(hist30)
    daily_pct = ((price - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0
    span = max(high52 - low52, 0.01)
    pos52 = max(0.0, min(1.0, (price - low52) / span))

    if price >= ma200 and price >= ma60:
        trend_type, trend_lbl = "bull", "多头趋势"
    elif price < ma200 and price < ma60:
        trend_type, trend_lbl = "bear", "空头警示"
    else:
        trend_type, trend_lbl = "hold", "震荡整理"

    score = 50
    reasons = []
    buy_t = float(item["buy_target"])
    sell_t = float(item["sell_target"])
    rsi_b = float(item.get("rsi_buy", 35))
    rsi_s = float(item.get("rsi_sell", 70))

    if rules.get("trend", True):
        if trend_type == "bull":
            score += 8
            reasons.append("MA60/200多头趋势")
        elif trend_type == "bear":
            score -= 14
            reasons.append("跌破MA200防接飞刀")

    if rules.get("target", True):
        if price <= buy_t:
            score += 26
            reasons.append("触及目标买价")
        elif price <= buy_t * 1.03:
            score += 13
            reasons.append("接近买价区间")
        elif price >= sell_t:
            score -= 26
            reasons.append("触及目标卖价")
        elif price >= sell_t * 0.97:
            score -= 13
            reasons.append("接近止盈区间")

    if rules.get("ma20", True) and ma20 > 0:
        dev = (price - ma20) / ma20
        if dev <= -0.04:
            score += 12
            reasons.append("深度低于MA20")
        elif dev <= -0.015:
            score += 6
            reasons.append("回踩MA20下方")
        elif dev >= 0.05:
            score -= 12
            reasons.append("显著高于MA20")
        elif dev >= 0.025:
            score -= 6
            reasons.append("短线偏离均线")

    if rules.get("rsi", True):
        if rsi <= rsi_b:
            score += 14
            reasons.append(f"RSI超卖({rsi:.0f})")
        elif rsi <= rsi_b + 8:
            score += 7
            reasons.append(f"RSI偏低({rsi:.0f})")
        elif rsi >= rsi_s:
            score -= 14
            reasons.append(f"RSI超买({rsi:.0f})")
        elif rsi >= rsi_s - 8:
            score -= 7
            reasons.append(f"RSI偏热({rsi:.0f})")

    if rules.get("macd", True):
        if macd_h > 0 and macd_ph <= 0:
            score += 10
            reasons.append("MACD金叉确认")
        elif macd_h < 0 and macd_h > macd_ph:
            score += 5
            reasons.append("MACD绿柱缩短")
        elif macd_h < 0 and macd_ph >= 0:
            score -= 10
            reasons.append("MACD死叉转弱")
        elif macd_h > 0 and macd_h < macd_ph:
            score -= 5
            reasons.append("MACD红柱缩短")

    if rules.get("volume", True) and vol_ratio is not None:
        if daily_pct <= -1.5 and vol_ratio >= 1.5:
            score -= 8
            reasons.append(f"放量下跌({vol_ratio:.1f}x)")
        elif daily_pct < 0 and vol_ratio <= 0.8:
            score += 6
            reasons.append(f"缩量回踩({vol_ratio:.1f}x)")
        elif daily_pct >= 1.5 and vol_ratio >= 1.5:
            score += 5
            reasons.append(f"放量上攻({vol_ratio:.1f}x)")

    if rules.get("range52", True):
        if pos52 <= 0.25:
            score += 8
            reasons.append("52周低位区间")
        elif pos52 >= 0.85:
            score -= 8
            reasons.append("52周高位区间")

    if rules.get("trend", True) and trend_type == "bear" and score > 68:
        score = 68

    if earnings_days is not None and 0 <= earnings_days <= 7:
        reasons.insert(0, f"⚠️距财报{earnings_days}天")

    score = max(0, min(100, round(score)))
    if score >= 75:
        label, cat = "强买入", "buy"
    elif score >= 60:
        label = "左侧关注" if (rules.get("trend", True) and trend_type == "bear") else "关注买入"
        cat = "buy"
    elif score <= 25:
        label, cat = "强卖出", "sell"
    elif score <= 40:
        label, cat = "关注卖出", "sell"
    else:
        label, cat = "观望", "hold"

    return score, label, cat, trend_lbl, ma20, rsi, macd_lbl, reasons


def post_json(url, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def send_notifications(title, body):
    pushplus = os.getenv("PUSHPLUS_TOKEN", "").strip()
    feishu = os.getenv("FEISHU_WEBHOOK", "").strip()
    dingtalk = os.getenv("DINGTALK_WEBHOOK", "").strip()
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if pushplus:
        post_json("https://www.pushplus.plus/send", {"token": pushplus, "title": title, "content": body.replace("\n", "<br/>"), "template": "html"})
    if feishu:
        post_json(feishu, {"msg_type": "text", "content": {"text": f"{title}\n\n{body}"}})
    if dingtalk:
        post_json(dingtalk, {"msgtype": "text", "text": {"content": f"{title}\n\n{body}"}})
    if tg_token and tg_chat:
        post_json(f"https://api.telegram.org/bot{tg_token}/sendMessage", {"chat_id": tg_chat, "text": f"{title}\n\n{body}"})


def main():
    with open("config/watchlist.json", "r", encoding="utf-8") as f:
        cfg = json.load(f)

    rules = cfg.get("rules", {})
    market = fetch_vix()
    stocks_out = []
    alerts = []

    for item in cfg.get("watchlist", []):
        sym = item["symbol"]
        yf_sym = sym.replace(".", "-") if sym == "BRK.B" else sym
        tk = yf.Ticker(yf_sym)
        df = tk.history(period="1y")
        if df.empty:
            continue

        closes = [round(float(x), 2) for x in df["Close"].dropna().tolist()]
        vols = [float(x) for x in df["Volume"].dropna().tolist()]
        price = closes[-1]
        prev_close = closes[-2] if len(closes) >= 2 else price
        low52 = round(float(df["Low"].min()), 2)
        high52 = round(float(df["High"].max()), 2)
        hist30 = closes[-30:]
        ma60 = round(sum(closes[-60:]) / len(closes[-60:]), 2)
        ma200 = round(sum(closes[-200:]) / len(closes[-200:]), 2)

        vol_ratio = None
        if len(vols) >= 20:
            avg_vol20 = sum(vols[-21:-1]) / 20.0 if len(vols) >= 21 else sum(vols[-20:]) / 20.0
            if avg_vol20 > 0:
                vol_ratio = round(vols[-1] / avg_vol20, 2)

        pe, earnings_days = fetch_pe_and_earnings(tk)
        score, label, cat, trend_lbl, ma20, rsi, macd_lbl, reasons = score_stock_v2(
            item, price, prev_close, hist30, ma60, ma200, low52, high52, vol_ratio, earnings_days, rules
        )
        currency = detect_currency(sym)

        stocks_out.append({
            "symbol": sym,
            "name": item["name"],
            "currency": currency,
            "price": price,
            "prevClose": prev_close,
            "ma60": ma60,
            "ma200": ma200,
            "low52": low52,
            "high52": high52,
            "pe": pe,
            "volRatio": vol_ratio,
            "earningsDays": earnings_days,
            "buyTarget": float(item["buy_target"]),
            "sellTarget": float(item["sell_target"]),
            "rsiBuy": float(item.get("rsi_buy", 35)),
            "rsiSell": float(item.get("rsi_sell", 70)),
            "history": hist30,
        })

        if cat in ("buy", "sell"):
            icon = "🟢" if cat == "buy" and trend_lbl != "空头警示" else ("🟡" if cat == "buy" else "🔴")
            vol_s = f"{vol_ratio:.1f}x" if vol_ratio is not None else "--"
            alerts.append(
                f"{icon} {sym} [{label} · {score}分 · {trend_lbl}]\n"
                f"现价: {currency}{price:.2f} | MA20: {ma20:.2f} | RSI: {rsi:.1f} | MACD: {macd_lbl} | 量比: {vol_s}\n"
                f"依据: {'、'.join(reasons)}"
            )

    indices = fetch_regional_indices()
    hot_stocks = fetch_hot_stocks()
    news_items = fetch_market_news()

    tz_cn = timezone(timedelta(hours=8))
    now_str = datetime.now(tz_cn).strftime("%Y-%m-%d %H:%M (UTC+8)")
    os.makedirs("data", exist_ok=True)
    payload = {
        "updated_at": now_str,
        "market": market,
        "indices": indices,
        "stocks": stocks_out,
        "hot_stocks": hot_stocks,
        "industries": fetch_industry_stocks(),
        "news": news_items,
    }
    with open("data/signals.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    if alerts:
        vix_str = f"{market['vix']:.2f}" if market.get("vix") is not None else "--"
        send_notifications(
            "【智信号 V3】多维度股票买卖提醒",
            f"检测时间：{now_str}\n大盘恐慌指数 VIX：{vix_str}\n\n" + "\n\n".join(alerts),
        )
    print(f"V3 Done. Updated {len(stocks_out)} watchlist, {len(hot_stocks)} hot stocks, {len(news_items)} news, {len(alerts)} alerts.")


if __name__ == "__main__":
    main()
