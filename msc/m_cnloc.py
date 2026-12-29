# extract_locations.py
"""
从自由文本中提取多个中文地名，依赖 cnloc，不修改其源码。
"""
import pandas as pd
import re
from cnloc import (
    address_parser,
    RANK_PROVINCE, RANK_CITY, RANK_COUNTY,
    FULL_NAME, SHORT_NAME,
    DEFAULT_YEAR,
    LEFT_TO_RIGHT, LOW_TO_HIGH,
)
from pypinyin import lazy_pinyin


def get_locations(text: str, year=DEFAULT_YEAR, county_short=True,
                  gap_threshold=6, mode=LEFT_TO_RIGHT, aliases: dict | None = None):
    """从一段文本中提取多个地名。返回 name + cnloc 原生 9 字段。"""
    if not text.strip():
        return pd.DataFrame()

    ap = address_parser
    if year not in ap.year_automatons:
        # noinspection PyProtectedMember
        ap._build_automaton([year])

    for k, v in {"呼市": "呼和浩特", "乌市": "乌鲁木齐", **(aliases or {})}.items():  # 别名替换：先换成标准名，再交给自动机
        text = text.replace(k, v)

    matches = [m for m in ap.get_best_matches(text.strip(), year) if m["name"] not in {"县", "市辖区"}]
    if not matches:
        return pd.DataFrame()

    def levels(m):
        a = m["adcode"]
        return {r for r, t in ((RANK_PROVINCE, 'province'),
                               (RANK_CITY, 'city'),
                               (RANK_COUNTY, 'county'))
                if a[(FULL_NAME, t)] or a[(SHORT_NAME, t)]}

    def codes(m):
        return {c for v in m["adcode"].values() for c in v}

    def related(prev, curr):
        pairs = {(RANK_PROVINCE, RANK_CITY),
                 (RANK_CITY, RANK_COUNTY),
                 (RANK_PROVINCE, RANK_COUNTY)}
        if not any((pl, cl) in pairs for pl in levels(prev) for cl in levels(curr)):
            return False
        pc = codes(prev)
        for cc in codes(curr):
            loc = ap.adcode_to_location.get((year, cc))
            if loc and (loc["province_adcode"] in pc or loc["city_adcode"] in pc):
                return True
        return False

    groups = [[matches[0]]]
    for prev, curr in zip(matches, matches[1:]):
        if curr["start"] - prev["end"] - 1 > gap_threshold or not related(prev, curr):
            groups.append([curr])
        else:
            groups[-1].append(curr)

    parse = ap.parse_low_to_high if mode == LOW_TO_HIGH else ap.parse_left_to_right
    return pd.DataFrame([{"name": g[0]["name"], **parse(g, year, county_short)} for g in groups])


def find_city_pinyin(text: str):
    """返回 [(拼音小写, start, end), ...]，text[start:end] 为原文片段。含城市+省份。"""
    if not text.strip():
        return pd.DataFrame()

    _fix = {"重庆": "chongqing", "厦门": "xiamen", "六安": "luan",
            "蚌埠": "bengbu", "长治": "changzhi", "朝阳": "chaoyang"}
    _noise = {"县", "市辖区", "省直辖县级行政区划", "自治区直辖县级行政区划"}  # city_short 里的非地名噪音

    def _build():
        s = set()
        for loc in address_parser.adcode_to_location.values():
            for f in ("province_short", "city_short"):
                short = loc.get(f)
                if short and short not in _noise:
                    s.add(_fix.get(short) or "".join(lazy_pinyin(short)).lower())
        return s

    if not find_city_pinyin.__dict__:
        find_city_pinyin.city_pinyin = _build()

    ret = [(m.group(), m.start(), m.end())
           for m in re.compile(r"[a-z]+").finditer(text.lower())
           if m.group() in find_city_pinyin.city_pinyin]
    return pd.DataFrame(ret, columns=["name", "start", "end"])


if __name__ == "__main__":
    cases = [
        "下周先去深圳对接项目，之后飞往杭州参加峰会，中途在南京鼓楼区停留两天，最后从广州返程，顺带考察苏州市的工厂。",
        "去北京和上海出差",
        "深圳→东莞→惠州，最后回香港",
        "从乌鲁木齐到喀什",
        "杭州、余杭、滨江三个地方",
        "在朝阳办理业务",
        "这条线路经过江苏、浙江、安徽三省",
        "南京栖霞丁家庄",
        "北京上海",
        "北京中卫",
        "乌鲁木齐呼和浩特",
        "广东省深圳市坪山区",
        "陕西省榆林市神木市",
    ]
    for case in cases:
        df = get_locations(case)
        print(df.to_string())

    for case in [
        'shenzhen/ct-guangzhou/ct'
    ]:
        print(find_city_pinyin(case).to_string())
