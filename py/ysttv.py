#!/usr/bin/python
# -*- coding: utf-8 -*-
"""ysttv.com 蜘蛛源（91成人短剧）。

站点结构（2026-12-13 实抓核对）：
  分类列表   /{分类}/                 翻页 /{分类}/page/{n}/
  标签列表   /biaoqian/{slug}/        翻页 /biaoqian/{slug}/page/{n}/（data-jump-tpl）
  搜索       /search/{kw}/            翻页 /search/{kw}/{n}/
  详情       /{分类}/{id}-{slug}/     视频；漫画/小说为 /{分类}/{id}/（无 slug）
  播放页     /{分类}/{id}-{slug}/{集}/ 内嵌 playInitialData 的 current.src 已为空串

取流协议（2026-12-13 抓包确认）：真实流走
  POST /api/videos/{作品id}/episodes/{集号}/playback
JSON body 可为 {}，游客可调；响应 data.streams.main 即带 auth_key 签名的
m3u8（标准 AES-128，播放器自解）。签名有时效，必须在播放时现取。

分类页 sort=hot 为未接线 UI，筛选面板不放排序。

解析层为纯 regex，刻意不用 lxml：
  壳端（chaquopy）lxml 对 str 输入有 encoding 猜测行为，真机实锤
  XMLSyntaxError: encoding not supported USC4 little endian（首页/详情
  全空）。regex 在任何 lxml 版本下行为恒定。

图片层（2026-12-13 真机"无图片"定位）：站内全部图片（pic.hfdqcn.cn）
均为 AES-128-CBC 加密密文（NoPadding，magic 0xFA0A3ED5 非图片字节），
浏览器端经 plugins/crypto-worker.js 解密渲染；逆向常量（pycryptodome
真图实证）：
  key = "f5d965df75336270", iv = "97b60394abc2fbe1"（16 字节 ASCII）
worker 配置以十进制字符码段（"102_53_..._48"）传递，字节侧等价。
py 侧把 vod_pic 包装成本地 localProxy 图片链：明文 magic 命中直接回，
密文先块级探测、整图解密后回明文；无 Crypto 环境退化纯 Python AES
（NIST 向量对齐 wbbb.py 生产实现）。
"""
import re
import json
import base64
import html as _html
import requests
from urllib.parse import quote, unquote
from base.spider import Spider

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# 站点六个内容分类，name 为展示名，key 为 URL 一级目录
CATS = [
    ("duanju", "短剧"),
    ("manju", "漫剧"),
    ("zhenrenju", "真人剧"),
    ("shipin", "视频"),
    ("manhua", "漫画"),
    ("xiaoshuo", "小说"),
]

# 标签取自 /biaoqian/ 标签榜，slug 为 URL 目录
TAGS = [
    ("aiduanju", "AI短剧"), ("doushiduanju", "都市短剧"), ("chengrenduanju", "成人短剧"),
    ("diaojiaoduanju", "调教短剧"), ("gufengduanju", "古风短剧"), ("xuanhuanduanju", "玄幻短剧"),
    ("mogaiduanju", "魔改短剧"), ("xiaoyuanduanju", "校园短剧"), ("xianxiaduanju", "仙侠短剧"),
    ("qihuanduanju", "奇幻短剧"), ("91chengrenduanju", "91成人短剧"), ("aishipin", "AI视频"),
    ("aimanju", "AI漫剧"), ("aimogai", "AI魔改"), ("chengrenmanhua", "成人漫画"),
    ("chengrenshipin", "成人视频"), ("aichengrenxiaoshuo", "AI成人小说"),
    ("aichengrenduanju", "AI成人短剧"), ("juqing", "剧情"), ("gaoyanzhi", "高颜值"),
    ("nvshen", "女神"), ("mote", "模特"), ("mingxing", "明星"), ("wanghong", "网红"),
    ("qingchun", "清纯"), ("ai", "AI"), ("shunv", "熟女"), ("yujie", "御姐"),
    ("qipao", "旗袍"), ("cosplay", "Cosplay"), ("niandai", "年代"), ("xiandai", "现代"),
    ("gufeng", "古风"), ("zhifu", "制服"), ("nvpu", "女仆"), ("jiaoshi", "教师"),
    ("laoshi", "老师"), ("youhuo", "诱惑"), ("xinggan", "性感"), ("qingmeizhuma", "青梅竹马"),
    ("xianhunhouai", "先婚后爱"), ("nixi", "逆袭"), ("fuchou", "复仇"), ("zhongsheng", "重生"),
    ("tianchong", "甜宠"), ("chuanyue", "穿越"), ("duoluo", "堕落"), ("diaojiao", "调教"),
    ("meiru", "美乳"), ("meitui", "美腿"), ("siwa", "丝袜"), ("wutao", "无套"),
    ("lunli", "伦理"), ("jiating", "家庭"), ("qinggan", "情感"), ("chunai", "纯爱"),
    ("renqichugui", "人妻出轨"), ("hunwaiqing", "婚外情"), ("xuexiao", "学校"),
    ("zhichang", "职场"), ("tiaowu", "跳舞"), ("chugui", "出轨"), ("lvmao", "绿帽"),
    ("baihu", "白虎"), ("nvshangwei", "女上位"), ("kaitui", "开腿"), ("mugou", "母狗"),
    ("nvnu", "女奴"), ("jiatinglunli", "家庭伦理"), ("fanzhuan", "反转"), ("xuanyi", "悬疑"),
    ("qihuan", "奇幻"), ("kehuan", "科幻"), ("xitong", "系统"), ("juexing", "觉醒"),
    ("chengzhang", "成长"), ("duoren", "多人"), ("ol", "OL"),
]

_COMIC_CATS = ("manhua", "xiaoshuo")

# 占位图与站点自有静态资源，海报需排除
BADIMG = ("logo", "favicon", "avatar", "icon", "placeholder", "loading",
          "static/web/images", "qrcode", "banner", "empty", "sprite",
          "yandex", "metrika", "googletagmanager", "google-analytics")

RE_CARD_A = re.compile(r"<a\s([^>]*)>(.*?)</a>", re.S)
RE_IMG = re.compile(r"<img\b([^>]*)>", re.S)


def _now_str():
    try:
        import time as _t
        return _t.strftime("%H:%M:%S")
    except Exception:
        return ""


def _qs_of(u):
    from urllib.parse import parse_qs, urlsplit
    return parse_qs(urlsplit(str(u)).query)


# ---------------------------------------------------------------- 图解密层
# 纯 Python AES-128-CBC 解密（仅 decrypt/NoPadding，壳内无 Crypto 时兜底）。
# 布局与 wbbb.py 生产实现一致（NIST 向量对齐），但**无 PKCS7 剥除**：
# 站点图密文 NoPadding，末块是图数据，剥除会截尾坏图。
_SBOX = (
    99, 124, 119, 123, 242, 107, 111, 197, 48, 1, 103, 43, 254, 215, 171, 118,
    202, 130, 201, 125, 250, 89, 71, 240, 173, 212, 162, 175, 156, 164, 114,
    192, 183, 253, 147, 38, 54, 63, 247, 204, 52, 165, 229, 241, 113, 216, 49,
    21, 4, 199, 35, 195, 24, 150, 5, 154, 7, 18, 128, 226, 235, 39, 178, 117,
    9, 131, 44, 26, 27, 110, 90, 160, 82, 59, 214, 179, 41, 227, 47, 132, 83,
    209, 0, 237, 32, 252, 177, 91, 106, 203, 190, 57, 74, 76, 88, 207, 208, 239,
    170, 251, 67, 77, 51, 133, 69, 249, 2, 127, 80, 60, 159, 168, 81, 163, 64,
    143, 146, 157, 56, 245, 188, 182, 218, 33, 16, 255, 243, 210, 205, 12, 19,
    236, 95, 151, 68, 23, 196, 167, 126, 61, 100, 93, 25, 115, 96, 129, 79, 220,
    34, 42, 144, 136, 70, 238, 184, 20, 222, 94, 11, 219, 224, 50, 58, 10, 73,
    6, 36, 92, 194, 211, 172, 98, 145, 149, 228, 121, 231, 200, 55, 109, 141,
    213, 78, 169, 108, 86, 244, 234, 101, 122, 174, 8, 186, 120, 37, 46, 28, 166,
    180, 198, 232, 221, 116, 31, 75, 189, 139, 138, 112, 62, 181, 102, 72, 3,
    246, 14, 97, 53, 87, 185, 134, 193, 29, 158, 225, 248, 152, 17, 105, 217,
    142, 148, 155, 30, 135, 233, 206, 85, 40, 223, 140, 161, 137, 13, 191, 230,
    66, 104, 65, 153, 45, 15, 176, 84, 187, 22,
)
_RCON = (0x00, 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)
_SBOX_REV = None   # 反 S 盒缓存（首次解密时构建）

# crypto-worker.js 常量（十进制字符码段），pycryptodome 真图实证：
#   i0.media_key = "102_53_100_57_54_53_100_102_55_53_51_51_54_50_55_48"
#   i0.media_iv  = "57_55_98_54_48_51_57_52_97_98_99_50_102_98_101_49"
_IMG_KEY = b"f5d965df75336270"
_IMG_IV = b"97b60394abc2fbe1"


def _cbc_aes(data, key, iv):
    """AES-128-CBC 解密，输出完整明文（无填充剥除）。"""
    sbox = _SBOX
    sbox_rev = _SBOX_REV
    if sbox_rev is None:
        sbox_rev = [0] * 256
        for i, v in enumerate(sbox):
            sbox_rev[v] = i
        globals()["_SBOX_REV"] = sbox_rev

    def xtime(a):
        return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1) & 0xFF

    def expand(k):
        w = list(k)
        for i in range(4, 44):
            t = w[(i - 1) * 4:i * 4]
            if i % 4 == 0:
                t = [sbox[t[1]] ^ _RCON[i // 4], sbox[t[2]], sbox[t[3]], sbox[t[0]]]
            for j in range(4):
                w.append(w[(i - 4) * 4 + j] ^ t[j])
        return w

    def sub_shift(state, inv):
        if not inv:
            for i in range(16):
                state[i] = sbox[state[i]]
            for r in range(1, 4):
                row = [state[r + 4 * c] for c in range(4)]
                row = row[r:] + row[:r]
                for c in range(4):
                    state[r + 4 * c] = row[c]
        else:
            for r in range(1, 4):
                row = [state[r + 4 * c] for c in range(4)]
                row = row[4 - r:] + row[:4 - r]
                for c in range(4):
                    state[r + 4 * c] = row[c]
            for i in range(16):
                state[i] = sbox_rev[state[i]]

    def mix_columns(state, inv):
        for c in range(4):
            col = [state[4 * c + r] for r in range(4)]
            if not inv:
                a = col
                state[4 * c + 0] = xtime(a[0]) ^ xtime(a[1]) ^ a[1] ^ a[2] ^ a[3]
                state[4 * c + 1] = a[0] ^ xtime(a[1]) ^ a[2] ^ a[2] ^ a[3]
                state[4 * c + 2] = a[0] ^ a[1] ^ xtime(a[2]) ^ a[3] ^ a[3]
                state[4 * c + 3] = xtime(a[0]) ^ a[0] ^ a[1] ^ a[2] ^ xtime(a[3])
            else:
                a = col

                def mul(x, n):
                    r = 0
                    for _ in range(4):
                        if n & 1:
                            r ^= x
                        hi = x & 0x80
                        x = (x << 1) & 0xFF
                        if hi:
                            x ^= 0x1B
                        n >>= 1
                    return r

                state[4 * c + 0] = mul(a[0], 14) ^ mul(a[1], 11) ^ mul(a[2], 13) ^ mul(a[3], 9)
                state[4 * c + 1] = mul(a[0], 9) ^ mul(a[1], 14) ^ mul(a[2], 11) ^ mul(a[3], 13)
                state[4 * c + 2] = mul(a[0], 13) ^ mul(a[1], 9) ^ mul(a[2], 14) ^ mul(a[3], 11)
                state[4 * c + 3] = mul(a[0], 11) ^ mul(a[1], 13) ^ mul(a[2], 9) ^ mul(a[3], 14)

    def add_round(state, rk):
        for i in range(16):
            state[i] ^= rk[i]

    rk = expand(key)
    n = len(data) - (len(data) % 16)
    out = bytearray()
    prev = list(iv[:16])
    for off in range(0, n, 16):
        block = list(data[off:off + 16])
        orig = block[:]
        add_round(block, rk[160:176])           # w[40..43]：InvCipher 先加末轮钥
        for rnd in range(9, 0, -1):
            sub_shift(block, True)
            add_round(block, rk[rnd * 16:rnd * 16 + 16])
            mix_columns(block, True)
        sub_shift(block, True)
        add_round(block, rk[0:16])
        for i in range(16):
            out.append(block[i] ^ prev[i])
        prev = orig
    return bytes(out)


def _decrypt_img(data):
    """站点图密文 → 明文字节：优先 pycryptodome（秒级/图），壳内无 Crypto
    时退化为纯 Python AES（同 key/iv/NoPadding）。空/非对齐输入返回 b""。"""
    if not data or len(data) % 16:
        return b""
    try:
        from Crypto.Cipher import AES as _AES
        return _AES.new(_IMG_KEY, _AES.MODE_CBC, _IMG_IV).decrypt(data)
    except Exception:
        pass
    try:
        from Cryptodome.Cipher import AES as _AES2  # pycryptodomex 变体
        return _AES2.new(_IMG_KEY, _AES2.MODE_CBC, _IMG_IV).decrypt(data)
    except Exception:
        pass
    return _cbc_aes(data, _IMG_KEY, _IMG_IV)


class Spider(Spider):
    def getName(self):
        return "91成人短剧"

    def init(self, extend=""):
        self.host = "https://www.ysttv.com"
        if isinstance(extend, dict):
            ext = extend
        else:
            try:
                ext = json.loads(str(extend)) if str(extend).strip().startswith("{") else {}
            except Exception:
                ext = {}
        if ext.get("host"):
            self.host = str(ext["host"]).strip().rstrip("/")
        self.ua = str(ext.get("ua") or UA)
        self.timeout = int(ext.get("timeout") or 15)
        # 图片是否走本地代理解密（默认开）。真机 A/B 用：设为 0 时 vod_pic
        # 直接给 CDN 原图（图片因站点 AES 加密而显示不出来，但可判定崩溃
        # 是否由代理链引起）。
        self.img_proxy = str(ext.get("imgProxy", "1")).strip() not in (
            "0", "false", "False", "no", "off")
        # 诊断：把壳内可用的代理 API 与实际生成的 URL 写进 vod_name 前缀，
        # 便于在真机界面直接看到（diag=1 开启）。
        self.diag = str(ext.get("diag", "0")).strip() in ("1", "true", "True", "yes")
        # 代理打点日志始终开启（写入小文件，副作用可忽略），便于真机定位
        # 壳是否调用代理入口、传入 param 形态。
        self.hit_log = True
        self.categories = [{"type_id": k, "type_name": n} for k, n in CATS]
        self.filters = self._build_filters()

    # ---------- 筛选项 ----------
    def _build_filters(self):
        fl = {}
        tag_values = [{"n": "全部", "v": ""}] + [{"n": n, "v": s} for s, n in TAGS]
        for key, _name in CATS:
            fl[key] = [{"key": "tag", "name": "标签", "value": tag_values}]
        return fl

    # ---------- HTTP ----------
    def _full(self, path):
        if not path:
            return ""
        p = str(path).strip()
        if p.startswith("//"):
            return "https:" + p
        if p.startswith("http"):
            return p
        if not p.startswith("/"):
            p = "/" + p
        return (getattr(self, "host", None) or "https://www.ysttv.com") + p

    def _headers(self, referer=None):
        return {"User-Agent": self.ua,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": referer or (self.host + "/")}

    def _get(self, path, referer=None):
        url = self._full(path)
        try:
            r = requests.get(url, headers=self._headers(referer), timeout=self.timeout,
                             allow_redirects=True)
        except Exception:
            return ""
        if r.status_code >= 400:
            return ""
        # 全站 UTF-8。响应头缺 charset 时 requests 默认 ISO-8859-1，壳端
        # chardet 探测会把整页误判成 USC-4LE（真机实锤）。不信任头与
        # 探测，直接按字节强解。
        return (r.content or b"").decode("utf-8", "replace").lstrip("\ufeff")

    def _playback_api(self, vid, ep):
        """POST playback 接口拿当前集签名 m3u8（游客可调，body 可为空对象）。"""
        if not str(vid or "").strip().isdigit() or not str(ep or "").strip().isdigit():
            return ""
        url = "%s/api/videos/%s/episodes/%s/playback" % (self.host, vid, ep)
        h = self._headers()
        h.update({"Accept": "application/json, text/javascript, */*; q=0.01",
                  "Content-Type": "application/json",
                  "Origin": self.host,
                  "X-Requested-With": "XMLHttpRequest"})
        try:
            r = requests.post(url, headers=h, data="{}", timeout=self.timeout)
        except Exception:
            return ""
        if r.status_code >= 400:
            return ""
        try:
            data = (json.loads((r.content or b"").decode("utf-8", "replace"))
                    or {}).get("data") or {}
        except Exception:
            return ""
        st = data.get("streams") or {}
        return str(st.get("main") or st.get("preview") or "").strip()

    # ---------- 文本/片段提取（纯 regex，不依赖 lxml） ----------
    def _attr(self, attrs, name):
        m = re.search(r'%s="([^"]*)"' % re.escape(name), attrs or "")
        return _html.unescape(m.group(1)).strip() if m else ""

    def _strip(self, s):
        return _html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()

    def _good_img(self, v):
        if not v:
            return False
        s = str(v).strip()
        if not s or s.startswith("data:"):
            return False
        low = s.lower()
        if not any(b in low for b in BADIMG):
            return True
        # 宿主代理形态（do=py？url=b64）不得被 host 词表误杀
        try:
            raw = self._d64(_qs_of(s).get("url", [""])[0])
        except Exception:
            raw = ""
        if raw.startswith("http"):
            low2 = raw.lower()
            return not any(b in low2 for b in BADIMG)
        return False

    def _img_of(self, frag):
        """片段内第一张可用图：优先 data-src 懒加载，回退 src。"""
        for im in RE_IMG.finditer(frag or ""):
            attrs = im.group(1)
            for at in ("data-src", "src"):
                m = re.search(r'%s="([^"]+)"' % at, attrs)
                if m:
                    v = _html.unescape(m.group(1)).strip()
                    if self._good_img(v):
                        return self._wrap_pic(self._full(v))
        return ""

    def _diag_tag(self):
        """诊断标签：显示壳内实际可用的代理 API 与生成的 URL 形态。"""
        if not getattr(self, "diag", False):
            return ""
        info = []
        for api in ("proxyUrl", "getProxyUrl"):
            try:
                m = getattr(self, api)
                u = ""
                if api == "proxyUrl":
                    u = str(m({"url": "https://x/y.jpg"}))
                else:
                    u = str(m())
                info.append("%s=%s" % (api, u[:60]))
            except Exception as e:
                info.append("%s=ERR(%s)" % (api, str(e)[:40]))
        try:
            from com.github.catvod import Proxy
            info.append("Proxy.getUrl=%s" % str(Proxy.getUrl(True))[:60])
        except Exception as e:
            info.append("Proxy=ERR(%s)" % str(e)[:30])
        return "[%s] " % " | ".join(info)

    def _parse_cards(self, body):
        if not body:
            return []
        out, seen = [], set()
        for m in RE_CARD_A.finditer(body):
            attrs, inner = m.group(1), m.group(2)
            if "card" not in self._attr(attrs, "class"):
                continue
            href = self._attr(attrs, "href")
            mm = re.search(r"/([a-z-]+)/(\d+)(?:-[a-z0-9\-]+)?/?", href)
            if not mm:
                continue
            cat, vid = mm.group(1), mm.group(2)
            if vid in seen:
                continue
            name = (self._attr(attrs, "data-track-item-name")
                    or (lambda h: self._strip(h.group(1)) if h else "")(
                        re.search(r"<h3[^>]*>(.*?)</h3>", inner, re.S)))
            if not name:
                im = re.search(r'<img\b[^>]*\balt="([^"]*)"', inner, re.S)
                name = _html.unescape(im.group(1)).strip() if im else ""
            if not name:
                continue
            seen.add(vid)
            meta = ""
            mm2 = re.search(r'<div class="meta">(.*?)</div>', inner, re.S)
            if mm2:
                meta = re.sub(r"\s+", " ", self._strip(mm2.group(1))).strip()
            out.append({"vod_id": "%s-%s" % (cat, vid),
                        "vod_name": self._diag_tag() + name,
                        "vod_pic": self._img_of(inner),
                        "vod_remarks": meta[:40]})
        return out

    def _pager(self, body, pg):
        """站点 <nav class="pager" data-pages="N"> 提供总页数。
        总条数文案为「共 N 部」（分类/标签页）或「为你找到 N 部」（搜索页）。"""
        pc, total = 0, 0
        m = re.search(r'data-pages="(\d+)"', body or "")
        if m:
            pc = int(m.group(1))
        m = re.search(r"(?:共|为你找到)\s*([0-9,]+)\s*部", body or "")
        if m:
            total = int(m.group(1).replace(",", ""))
        return pg, max(pc, pg), total

    def _cat_path(self, key, tag, pg):
        # 标签页翻页为 /biaoqian/{slug}/page/{n}/（data-jump-tpl 实锚）
        p = pg if isinstance(pg, int) else 1
        if tag:
            slug = str(tag).strip("/")
            return "/biaoqian/%s/" % slug if p == 1 else "/biaoqian/%s/page/%d/" % (slug, p)
        base = "/" + str(key).strip("/")
        return base + "/" if p == 1 else base + "/page/%d/" % p

    def _ex(self, filter, extend):
        ex = {}
        if isinstance(extend, dict):
            ex.update({k: v for k, v in extend.items() if v not in (None, "")})
        if isinstance(filter, dict):
            ex.update({k: v for k, v in filter.items() if v not in (None, "")})
        return ex

    def _parse_id(self, raw):
        """vod_id 三形态：{cat}-{vid}（本源自产）、URL、纯数字。"""
        raw = str(raw or "").strip()
        m = re.match(r"^([a-z-]+)[-_](\d+)", raw)
        if m:
            return m.group(1), m.group(2)
        m = re.search(r"/([a-z-]+)/(\d+)", raw)
        if m:
            return m.group(1), m.group(2)
        m = re.search(r"(\d+)", raw)
        if m:
            return "duanju", m.group(1)
        return "", ""

    # ---------- TVBox 接口 ----------
    def homeContent(self, filter):
        body = self._get("/")
        return {"class": self.categories, "list": self._parse_cards(body),
                "filters": self.filters}

    def homeVideoContent(self):
        return {"list": self._parse_cards(self._get("/"))}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = max(1, int(str(pg or 1)))
        except Exception:
            page = 1
        key = str(tid or "duanju").strip("/") or "duanju"
        ex = self._ex(filter, extend)
        tag = str(ex.get("tag") or "").strip("/")
        body = self._get(self._cat_path(key, tag, page))
        cur, pc, total = self._pager(body, page)
        return {"page": cur, "pagecount": pc, "limit": 24, "total": total,
                "list": self._parse_cards(body)}

    def detailContent(self, ids):
        raw = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids)
        cat, vid = self._parse_id(raw)
        if not vid:
            return {"list": []}
        # 不带 slug 直接请求，视频分类站点 301 到规范页，requests 自动跟随
        body = self._get("/%s/%s/" % (cat, vid))
        if not body or "页面走丢了" in body or "页面未找到" in body:
            return {"list": []}
        name = ""
        m = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
        if m:
            name = self._strip(m.group(1))
        pic = ""
        m = re.search(r'<div class="d-poster"[^>]*>(.*?)</div>', body, re.S)
        if m:
            pic = self._img_of(m.group(1))
        score = ""
        m = re.search(r'<b class="rv">([^<]*)</b>', body)
        if m:
            score = m.group(1).strip()
        status, eps_total = "", 0
        m = re.search(r'<dl class="work-meta".*?</dl>', body, re.S)
        if m:
            for it in re.finditer(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>",
                                  m.group(0), re.S):
                dt, dv = self._strip(it.group(1)), self._strip(it.group(2))
                if dt == "状态" and dv:
                    status = dv
                elif dt == "集数":
                    mm = re.search(r"(\d+)", dv)
                    if mm:
                        eps_total = int(mm.group(1))
        content = ""
        m = re.search(r'<p class="vi-text[^"]*"[^>]*>(.*?)</p>', body, re.S)
        if m:
            content = self._strip(m.group(1))
        tags = []
        m = re.search(r'<div class="d-tags">(.*?)</div>', body, re.S)
        if m:
            tags = [self._strip(x) for x in
                    re.findall(r"<a[^>]*>(.*?)</a>", m.group(1), re.S) if self._strip(x)]
        eps = []
        m = re.search(r'<div class="ep-grid[^"]*">(.*?)</div>', body, re.S)
        if m:
            for a in re.finditer(r"<a\s([^>]*)>(.*?)</a>", m.group(1), re.S):
                href = self._attr(a.group(1), "href")
                mm = re.search(r"/(\d+)/?$", href)
                if not mm:
                    continue
                num = self._strip(a.group(2)) or mm.group(1)
                eps.append("%s$%s" % (num, self._full(href)))
        if not eps:
            eps.append("正片$%s" % self._full("/%s/%s/1/" % (cat, vid)))
        remarks = score or status or ("共%d集" % eps_total if eps_total else "")
        vod = {"vod_id": "%s-%s" % (cat, vid), "vod_name": name, "vod_pic": pic,
               "vod_year": "", "vod_area": "", "vod_remarks": remarks,
               "vod_actor": "", "vod_director": "",
               "type_name": dict(CATS).get(cat, cat if cat else ""),
               "vod_content": content or ("标签: " + " / ".join(tags) if tags else "")}
        vod["vod_play_from"] = "在线播放"
        vod["vod_play_url"] = "#".join(eps)
        return {"list": [vod]}

    def searchContent(self, key, quick, pg="1"):
        try:
            page = max(1, int(str(pg or 1)))
        except Exception:
            page = 1
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": page, "pagecount": 1, "limit": 24, "total": 0}
        q = quote(kw, safe="")
        body = self._get("/search/%s/" % q if page == 1 else "/search/%s/%d/" % (q, page))
        cur, pc, total = self._pager(body, page)
        return {"list": self._parse_cards(body), "page": cur, "pagecount": pc,
                "limit": 24, "total": total}

    def _src_from_play(self, body):
        """播放页内嵌 JSON 的 current.src（旧内联方案，接口失效时兜底）。"""
        for m in re.finditer(r"<script[^>]*>(.*?)</script>", body or "", re.S):
            txt = (m.group(1) or "").strip()
            if '"current"' not in txt or '"src"' not in txt:
                continue
            try:
                data = json.loads(txt)
            except Exception:
                continue
            src = str((data.get("current") or {}).get("src") or "").strip()
            if src:
                return src
        return ""

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        if not raw:
            return {"parse": 0, "url": ""}
        url = raw if raw.startswith("http") else self._full(raw)
        # 播放页 URL /{cat}/{vid}-{slug}/{ep}/ 或 /{cat}/{vid}/{ep}/
        m = re.search(r"/(\d+)(?:-[a-z0-9\-]*)?/(\d+)/?$", url)
        if m:
            vid, ep = m.group(1), m.group(2)
        else:
            _cat, vid = self._parse_id(raw)
            ep = "1"
        src = self._playback_api(vid, ep)
        if not src and url:
            body = self._get(url)
            src = self._src_from_play(body)
        if src:
            return {"parse": 0, "url": src,
                    "header": {"User-Agent": self.ua, "Referer": self.host + "/"}}
        return {"parse": 1, "url": url, "header": self._headers(url)}

    # ---------- 其余契约 ----------
    def isVideoFormat(self, url):
        s = str(url or "").lower()
        return any(x in s for x in (".m3u8", ".mp4", ".flv", ".mkv", ".ts"))

    def manualVideoCheck(self):
        return False

    # ---------- 图片本地代理（壳经此拉取并解密图） ----------
    def _wrap_pic(self, url):
        u = str(url or "")
        if not u.startswith("http") or "do=py" in u:
            return u
        if not getattr(self, "img_proxy", True):
            return u          # 关闭代理：直给 CDN 原图（真机 A/B 用）
        try:
            root = self._img_proxy_url(u)
        except Exception:
            return u
        return root or u

    def _e64(self, text):
        return base64.urlsafe_b64encode(str(text or "").encode("utf-8")).decode(
            "ascii").rstrip("=")

    def _d64(self, text):
        try:
            import urllib.parse as _up
        except Exception:
            return ""
        try:
            from urllib.parse import unquote as _unq
        except Exception:
            def _unq(x, **kw):
                return x
        s = _unq(str(text or "")).strip().replace("-", "+").replace("_", "/")
        s += "=" * (-len(s) % 4)
        return base64.b64decode(s).decode("utf-8", "replace") if s else ""

    def _fetch_crypt_bytes(self, url):
        try:
            ua = getattr(self, "ua", None) or UA
            host = getattr(self, "host", None) or "https://www.ysttv.com"
            to = int(getattr(self, "timeout", 0) or 0) or 15
            r = requests.get(str(url), headers={"User-Agent": ua,
                                                "Referer": host + "/"},
                             timeout=max(10, to), stream=True)
            chunks = []
            for c in r.iter_content(chunk_size=65536):
                if c:
                    chunks.append(c)
                if sum(len(x) for x in chunks) >= 33554432:   # 32MB 上限
                    break
            return b"".join(chunks)
        except Exception:
            return b""

    def _mime_of(self, b):
        if b[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if b[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
            return "image/webp"
        if b[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        return ""

    def _probe_img(self, b):
        """明文 magic 命中返回 (mime, b)；否则 (None, b)。
        注意：站点密文头为随机字节（首测样本 \\xfa\\n>\\xd5 只是单图巧合，
        不同图密文头不同），不能按前缀判定加密，加密与否由"解密后能否
        出现图片 magic"裁决（与 crypto-worker.js 行为一致）。"""
        m = self._mime_of(b)
        if m:
            return m, b
        return None, b

    def _proxy_url(self, params=None):
        """生成代理 URL，兼容新旧两套 API：
          新 API：self.proxyUrl(params=None, local=True)
                  —— 字符串键值 dict，App 自动加 do／siteKey 并编码 query
                     （docs/development.md 422 行、python-crawler-migration.md 322 行）
          旧 API：self.getProxyUrl(local=True)
                  —— 返回 http://<ip>:<port>/proxy?do=py
        壳版本不同两者可用其一，按新优先、旧回退探测；都不可用时用 Java
        Proxy.getUrl 自行组装（端口动态，绝不写死）。
        """
        if params:
            try:
                u = self.proxyUrl(dict(params))
                if u:
                    return str(u)
            except Exception:
                pass
        try:
            u = self.getProxyUrl()
            if u:
                return str(u)
        except Exception:
            pass
        try:
            from com.github.catvod import Proxy
            return "%s?do=py" % Proxy.getUrl(True)
        except Exception:
            pass
        try:
            from com.github.catvod import Proxy
            return "http://%s:%s/proxy?do=py" % ("127.0.0.1", Proxy.getPort())
        except Exception:
            return "http://127.0.0.1:9978/proxy?do=py"

    def _img_proxy_url(self, url):
        """图片代理 URL：走新版 proxyUrl（App 负责编码与加 do），
        旧壳无 proxyUrl 时回退旧 getProxyUrl 并手工拼参数。"""
        u = str(url or "")
        if not u.startswith("http"):
            return ""
        try:
            root = self._proxy_url({"url": u, "type": "img"})
        except Exception:
            return ""
        if not root:
            return ""
        if "do=py" not in root:
            sep = "&" if "?" in root else "?"
            root = root + sep + "do=py"
        if "url=" not in root:
            sep = "&" if "?" in root else "?"
            root = "%s%surl=%s&type=img" % (root, sep, self._e64(u))
        return root

    # ---------- 代理 API（localProxy/proxy 契约: [status, mime, body, headers]） ----------
    def getProxyUrl(self, local=True):
        """基类 base.spider.getProxyUrl 实现为 f'{Proxy.getUrl(local)}?do=py'，
        Proxy.getUrl 走 com.github.catvod.Proxy.getUrl(local)，返回
        http://<ip>:<port>/proxy，端口由壳在 9978~9998 间动态选取
        （LOCAL.md：埠號從 9978 開始依序嘗試至 9998）。
        **不得写死端口**，否则请求会打到占用同端口的其它服务，
        壳侧表现为 NanoHTTPD "sendResponse(): Status can't be null."。
        """
        try:
            from com.github.catvod import Proxy  # 真壳：动态端口
            return "%s?do=py" % Proxy.getUrl(bool(local))
        except Exception:
            pass
        try:
            return super().getProxyUrl(local)
        except Exception:
            pass
        try:  # 最后兜底：用 Java 端口 API 组装，绝不写死 9978
            from com.github.catvod import Proxy
            from com.github.catvod.utils import Util
            ip = "127.0.0.1" if local else Util.getIp()
            return "http://%s:%s/proxy?do=py" % (ip, Proxy.getPort())
        except Exception:
            return "http://127.0.0.1:9978/proxy?do=py"

    def proxyM3U8(self, url):
        return url

    def enableBrokenHttps(self):
        return False

    def _proxy_hit_log(self, tag, extra=""):
        """代理诊断日志（默认关闭，需 extend {"diag":"1"} 开启）。

        2026-12-13 真机定位崩溃时用：写明壳到底调用哪个入口、传入的
        param 形态。壳实际传入形如：
          {'remote-addr':..., 'http-client-ip':..., 'host':...,
           'connection':'close', 'do':'py', 'type':'img', 'url':'<base64>'}
        """
        if not getattr(self, "hit_log", True):
            return
        try:
            line = "%s %s %s\n" % (tag, extra, _now_str())
        except Exception:
            return
        for p in ("/storage/emulated/0/box/py/_yst_hit.log",
                  "./_yst_hit.log",
                  "/data/local/tmp/_yst_hit.log"):
            try:
                with open(p, "a", encoding="utf-8") as f:
                    f.write(line)
                return
            except Exception:
                continue

    def proxy(self, param):
        """兼容入口：转发到 localProxy()。

        字节码实证（2026-12-13 反汇编壳 APK com/fongmi/chaquo/Spider.proxy）：
          const-string "localProxy" -> PyObject.callAttr
        即壳在 do=py 时调用的是 **Python 的 localProxy(param)**；
        Java 层的 Spider.proxy() 只是壳内部的一层封装。保留本方法是为了
        兼容其它壳版本/文档所述的 proxy(params) 统一入口（docs/development.md
        第 50 行、docs/python-crawler-migration.md 第 28/30 行）。
        """
        self._proxy_hit_log("proxy", str(param)[:160])
        return self.localProxy(param)

    def localProxy(self, param):
        """壳契约（docs/SPIDER.md「proxy — 本地代理」）：
          Object[]{ Integer statusCode, String mimeType, InputStream body }
          Object[]{ Integer statusCode, String mimeType, InputStream body,
                     Map<String,String> headers }   // 302 重定向用
        **必须返回四项**（TVBox_Spider_SKILL_fixed.md 检查项：「localProxy()
        必须返回长度为 4 的列表」）：壳按固定下标取 arr[0..3]，少一项会
        取到 null，进而在 NanoHTTPD 抛 "sendResponse(): Status can't be null."。
        """
        self._proxy_hit_log("localProxy", str(param)[:160])
        try:
            p = param or {}
            if isinstance(p, str):
                try:
                    p = json.loads(p)
                except Exception:
                    p = {}
            if not isinstance(p, dict):
                p = {}
            raw = p.get("url") or p.get("pdid") or ""
            if isinstance(raw, list):
                raw = raw[0] if raw else ""
            raw = str(raw or "").strip()
            typ = str(p.get("type") or p.get("action") or p.get("do") or "").strip().lower()
            if isinstance(typ, list):
                typ = str(typ[0] if typ else "").strip().lower()
            if not raw:
                return [404, "text/plain", b"", {}]
            url = raw if raw.startswith("http") else self._d64(raw)
            if not url.startswith("http"):
                return [404, "text/plain", b"", {}]
            if typ == "m3u8":
                return [302, "text/plain", b"", {"Location": url}]
            data = self._fetch_crypt_bytes(url)
            if not data:
                # 502(BAD_GATEWAY) 不在壳内置 NanoHTTPD Status 枚举里，
                # Status.lookup(502) 返回 null -> sendResponse 抛
                # "Status can't be null."。只能用枚举内的 500。
                return [500, "text/plain", b"", {}]
            mime, payload = self._probe_img(data)
            if not mime:
                # 明文 magic 落空：按站点 AES 密文处理（密文头为随机字节，
                # 无法按前缀判定加密，解后复检 magic 裁决——与
                # crypto-worker.js 行为一致，worker 也只认解密出来的 ffd8ff）。
                dec = _decrypt_img(data)
                mime, payload = self._probe_img(dec)
                if not mime:
                    # 同上：502 不合法，用枚举内的 500。
                    return [500, "text/plain", b"", {}]
            # 壳契约（字节码实证 com/fongmi/chaquo/Spider.proxy）：
            #   asList() -> get(0)=status / get(1)=mime / get(2)=body /
            #   get(3)=headers。必须恒为 4 元组 list，少一项 get(3) 会取到
            #   null headers。
            self._proxy_hit_log("RET", "mime=%s len=%s" % (mime, len(payload)))
            return [200, mime, payload, {}]
        except Exception as e:
            self._proxy_hit_log("EXC", "%s: %s" % (type(e).__name__, str(e)[:120]))
            return [500, "text/plain", b"", {}]

    def action(self, action):
        return None

    def destroy(self):
        return None
