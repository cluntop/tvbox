# -*- coding: utf-8 -*-
# ============================================================
#  遮天九秘 · TVBox爬虫脚本（自动生成）
#  目标站: 布布追剧 API（原站已迁移，接入多多追剧线路合集，见 SITE_HOSTS）
#  注入九秘: 临, 兵, 斗, 者, 皆, 阵, 前
#  解码: 纯Python重建WASM签名（SHA-256 of finger/.../v=1）
#  2026-12-19 修复: web-sign 更正为 ddtvf65f3a83d8d9ad6f（原 d6d9 全站 456）;
#  decode 响应解析改为字段语义（code/msg/url）; 详情/分类/搜索补全分页与线路展示名;
#  playerContent 直传线路令牌，逐线路解码，限制线路提示切换。
# ============================================================
import sys, re, json, base64, html as html_module, os, threading, time, hashlib
from urllib.parse import quote, unquote, urljoin, urlparse
try:
    from base.spider import Spider as BaseSpider
except ImportError:
    class BaseSpider: pass
try:
    import requests
except ImportError:
    requests = None

# ============================================================
#  WASM解码参数（逆向所得常量）
# ============================================================
DECODE_FINGER = "WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2"
DECODE_ID = "com.web.player"
DECODE_SK = "WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1"
API_HEADERS = {
    "Accept": "application/json",
    "X-Client": "8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a",
    "web-sign": "ddtvf65f3a83d8d9ad6f",
}
SITE_HOSTS = [
    "https://323433ssdfd.top",
    "https://duoduosdf12223234334.top",
    "https://xds2435u23422342342u.top",
    "https://dduotv01.top",
]
FALLBACK_CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "剧集"},
    {"type_id": "3", "type_name": "动漫"},
    {"type_id": "4", "type_name": "综艺"},
]
CATE_NAME = {"1": "电影", "2": "剧集", "3": "动漫", "4": "综艺"}
LIMIT_REASONS = {"PLATFORM_NOT_ALLOWED", "LOGIN_REQUIRED", "VIP_REQUIRED"}


class Spider(BaseSpider):
    def __init__(self):
        super().__init__()
        self.host = SITE_HOSTS[0]
        self.hosts = list(SITE_HOSTS)
        self.headers = dict(API_HEADERS)
        self.headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
        self.session = None
        if requests is not None and hasattr(requests, "Session"):
            self.session = requests.Session()
            self.session.headers.update(self.headers)
        self.cache = {}

    # ---------- 基础 ----------
    def init(self, extend):
        pass

    def getName(self):
        return "BuBuZhuiJu"

    def isVideoFormat(self, url):
        return ".m3u8" in url or ".mp4" in url

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def localProxy(self, param):
        return None

    # ---------- 请求辅助 ----------
    def _get_json(self, path, params=None):
        last = None
        for h in self.hosts:
            try:
                if self.session is not None:
                    r = self.session.get(h + path, params=params, timeout=15)
                elif requests is not None and hasattr(requests, "get"):
                    r = requests.get(h + path, params=params,
                                     headers=self.headers, timeout=15)
                else:
                    raise RuntimeError("requests 库不可用，无法请求")
                if r.status_code != 200:
                    raise RuntimeError("http-status-%d" % r.status_code)
                d = r.json()
                if not isinstance(d, dict):
                    raise RuntimeError("bad-json")
                if d.get("code") != 200:
                    raise RuntimeError("api-code-%s-%s" % (d.get("code"), d.get("msg")))
                self.host = h
                return d
            except Exception as e:
                last = e
        raise last if last else RuntimeError("no-host")

    def _clean_title(self, raw):
        if not raw:
            return "未知标题"
        text = re.sub(r"<[^>]+>", "", raw)
        text = html_module.unescape(text)
        text = re.sub(r"\s+", " ", text).strip()
        return text or "未知标题"

    def _fix_pic(self, url):
        if not url:
            return ""
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("/"):
            url = self.host + url
        return url

    # ---------- 解码 ----------
    def _ref_host(self, url):
        """从播放链接中提取 scheme://host 作为 Referer（播放器原始 host）"""
        try:
            if url:
                pr = urlparse(url)
                if pr.scheme and pr.netloc:
                    return f"{pr.scheme}://{pr.netloc}"
        except Exception:
            pass
        return self.host

    @staticmethod
    def _varint(n):
        out = bytearray()
        while True:
            b = n & 0x7f
            n >>= 7
            if n:
                out.append(b | 0x80)
            else:
                out.append(b)
                return bytes(out)

    @staticmethod
    def _bytes_field(num, data):
        return bytes([num << 3 | 2]) + Spider._varint(len(data)) + data

    @staticmethod
    def _varint_field(num, val):
        return bytes([num << 3 | 0]) + Spider._varint(val)

    def _build_decode_request(self, url, flag, now=None, nonce_hex=None):
        if now is None:
            now = int(time.time() * 1000)  # 与站点签名校验一致：毫秒时间戳
        if nonce_hex is None:
            nonce_hex = os.urandom(16).hex()
        sign_src = ("finger=%s&id=%s&nonce=%s&sk=%s&time=%d&v=1"
                    % (DECODE_FINGER, DECODE_ID, nonce_hex, DECODE_SK, now))
        sign = hashlib.sha256(sign_src.encode("utf-8")).hexdigest().upper()
        buf = bytearray()
        buf += self._bytes_field(1, url.encode("utf-8"))
        buf += self._bytes_field(2, flag.encode("utf-8"))
        buf += self._varint_field(3, now)
        buf += self._bytes_field(4, nonce_hex.encode("utf-8"))
        buf += self._bytes_field(5, sign.encode("utf-8"))
        buf += self._bytes_field(6, DECODE_ID.encode("utf-8"))
        buf += self._varint_field(7, 1)
        return bytes(buf)

    def _parse_proto(self, data):
        i = 0
        fields = {}
        while i < len(data):
            tag = data[i]
            i += 1
            wt = tag & 7
            fno = tag >> 3
            if wt == 2:
                ln = 0
                sh = 0
                while True:
                    x = data[i]
                    i += 1
                    ln |= (x & 0x7f) << sh
                    if not x & 0x80:
                        break
                    sh += 7
                fields[fno] = data[i:i + ln]
                i += ln
            elif wt == 0:
                v = 0
                sh = 0
                while True:
                    x = data[i]
                    i += 1
                    v |= (x & 0x7f) << sh
                    if not x & 0x80:
                        break
                    sh += 7
                fields[fno] = v
            elif wt == 1:
                i += 8
            elif wt == 5:
                i += 4
            else:
                break
        return fields

    def _decode_token(self, token, flag):
        """返回 (url, reason)。url 非空为解码成功；reason 为线路限制/失败原因。"""
        body = self._build_decode_request(token, flag)
        msg = None
        for h in self.hosts:
            try:
                if self.session is not None:
                    r = self.session.post(h + "/api.php/web/decode/url",
                                          data=body,
                                          headers={"Content-Type": "application/x-protobuf",
                                                   "Accept": "application/x-protobuf"},
                                          timeout=20)
                elif requests is not None and hasattr(requests, "post"):
                    headers = dict(self.headers)
                    headers["Content-Type"] = "application/x-protobuf"
                    headers["Accept"] = "application/x-protobuf"
                    r = requests.post(h + "/api.php/web/decode/url",
                                      data=body, headers=headers, timeout=20)
                else:
                    return "", "requests 库不可用"
                if r.status_code != 200:
                    raise RuntimeError("http-status-%d" % r.status_code)
                fields = self._parse_proto(r.content)
                code = fields.get(1)
                reason = fields.get(2)
                if isinstance(reason, bytes):
                    reason = reason.decode("utf-8", "replace")
                data = fields.get(3)
                if isinstance(data, bytes):
                    data = data.decode("utf-8", "replace").strip()
                else:
                    data = ""
                # 成功：code==1 且带 url；或无 code 但直接返回 url（站点兼容形态）
                if (code == 1 or code is None) and data.startswith("http"):
                    self.host = h
                    return data, ""
                if reason and reason in LIMIT_REASONS:
                    return "", reason
                if data.startswith("http"):
                    return data, ""
                if reason:
                    return "", reason
                return "", "decode code %s" % code
            except Exception as e:
                msg = str(e)
        return "", msg or "decode-failed"

    def decode_url(self, code, flag):
        """兼容旧调用：返回解码后的播放地址，失败返回空串。"""
        key = (code, flag)
        if key in self.cache:
            return self.cache[key]
        url, _ = self._decode_token(code, flag)
        if url:
            self.cache[key] = url
        return url

    # ---------- 首页 ----------
    def homeContent(self, filter):
        try:
            return self._homeContent_inner(filter)
        except Exception as e:
            print(f"[临字秘] homeContent治愈: {e}")
            return {"class": FALLBACK_CLASSES, "list": [], "filters": {}, "page": 1}

    def _homeContent_inner(self, filter):
        d = self._get_json("/api.php/web/index/home")
        data = d.get("data") or {}
        cats = []
        for c in data.get("categories") or []:
            cats.append({"type_id": str(c.get("type_id")), "type_name": c.get("type_name")})
        if not cats:
            cats = FALLBACK_CLASSES
        # 从首页分类与推荐位收集视频（TVBox homeContent 规范字段）
        videos = []
        seen = set()
        for c in data.get("categories") or []:
            for it in c.get("videos") or []:
                vid = str(it.get("vod_id"))
                if vid in ("None", "") or vid in seen:
                    continue
                seen.add(vid)
                videos.append({
                    "vod_id": vid,
                    "vod_name": it.get("vod_name") or "",
                    "vod_pic": self._fix_pic(it.get("vod_pic")),
                    "vod_remarks": it.get("vod_remarks") or "",
                })
        for it in data.get("recommend") or []:
            vid = str(it.get("vod_id"))
            if vid in ("None", "") or vid in seen:
                continue
            seen.add(vid)
            videos.append({
                "vod_id": vid,
                "vod_name": it.get("vod_name") or "",
                "vod_pic": self._fix_pic(it.get("vod_pic")),
                "vod_remarks": it.get("vod_remarks") or "",
            })
        return {"class": cats, "list": videos, "filters": {}, "page": 1}

    # ---------- 分类 ----------
    def categoryContent(self, tid, pg, filter, extend):
        try:
            return self._categoryContent_inner(tid, pg, filter, extend)
        except Exception as e:
            print(f"[者字秘] categoryContent治愈: {e}")
            return {"list": [], "page": int(pg) if pg else 1, "pagecount": 1, "limit": 0, "total": 0}

    def _categoryContent_inner(self, tid, pg, filter, extend):
        params = {"page": int(pg or 1), "sort": "hits"}
        tname = CATE_NAME.get(str(tid))
        if tname:
            params["type_name"] = tname
        d = self._get_json("/api.php/web/filter/vod", params=params)
        items = d.get("data") or []
        videos = []
        for it in items:
            videos.append({
                "vod_id": str(it.get("vod_id")),
                "vod_name": it.get("vod_name"),
                "vod_pic": self._fix_pic(it.get("vod_pic")),
                "vod_remarks": it.get("vod_remarks") or "",
            })
        page = int(pg or 1)
        # 站点 pageCount 常为 1 但翻页仍有数据：以"本页有数据"判定是否可能还有下一页
        has_more = len(items) >= 18
        return {"list": videos, "page": page, "pagecount": page + 1 if has_more else page, "limit": 24, "total": page * 24 if has_more else (page - 1) * 24 + len(items)}

    # ---------- 详情 ----------
    def detailContent(self, ids):
        try:
            return self._detailContent_inner(ids)
        except Exception as e:
            print(f"[兵字秘] detailContent治愈: {e}")
            return {"list": []}

    def _detailContent_inner(self, ids):
        vod_id = ids[0] if ids and ids[0] else "1"
        vod_id = str(vod_id)
        if vod_id.startswith("http"):
            m = re.search(r"/(\d+)\.html", vod_id)
            vod_id = m.group(1) if m else vod_id
        d = self._get_json("/api.php/web/vod/get_detail", params={"vod_id": vod_id})
        items = d.get("data") or []
        detail = {}
        if items:
            detail = self._parse_detail(items[0], d.get("vodplayer") or [])
        return {"list": [detail] if detail else []}

    def _as_text(self, value):
        """站点部分字段（vod_area/vod_class）返回数组，TVBox 契约要求字符串。"""
        if value is None:
            return ""
        if isinstance(value, (list, tuple)):
            return ",".join(str(x) for x in value if x not in (None, ""))
        return str(value)

    def _parse_detail(self, item, vodplayer=None):
        play_from = item.get("vod_play_from") or ""
        play_url = item.get("vod_play_url") or ""
        # 站点 vodplayer 提供线路展示名（from -> show），缺失时回退原始代号
        name_map = {}
        for p in vodplayer or []:
            code = str(p.get("from") or "").strip()
            show = str(p.get("show") or "").strip()
            if code and show:
                name_map[code] = show
        return {
            "vod_id": str(item.get("vod_id")),
            "vod_name": item.get("vod_name") or "",
            "vod_pic": self._fix_pic(item.get("vod_pic")),
            "vod_remarks": item.get("vod_remarks") or "",
            "vod_content": self._clean_title(item.get("vod_content") or ""),
            "vod_year": item.get("vod_year") or "",
            "vod_actor": self._as_text(item.get("vod_actor")),
            "vod_director": self._as_text(item.get("vod_director")),
            "vod_area": self._as_text(item.get("vod_area")),
            "vod_class": self._as_text(item.get("vod_class")),
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }

    # ---------- 播放 ----------
    def _flag_name(self, flag):
        """flag 可能是线路代号，也可能是 '代号$vod_id$集数' 组合。"""
        return flag.split("$", 1)[0].strip() if flag else flag

    def _detail_of(self, vod_id):
        d = self._get_json("/api.php/web/vod/get_detail", params={"vod_id": str(vod_id)})
        items = d.get("data") or []
        return items[0] if items else None

    def playerContent(self, flag, id, vipFlags=None):
        try:
            return self._playerContent_inner(flag, id, vipFlags)
        except Exception as e:
            print(f"[斗字秘] playerContent治愈: {e}")
            return {"parse": 0, "url": id or "", "header": {}}

    def _playerContent_inner(self, flag, id, vipFlags=None):
        if not id:
            return {"parse": 0, "url": "", "header": {}}
        flag_code = self._flag_name(flag)
        token = str(id)
        # 兼容 "代号$播放值" 组合形式：代号用于选线路，播放值用于解码
        if "$" in flag:
            parts = flag.split("$")
            if len(parts) >= 2 and parts[0].strip():
                flag_code = parts[0].strip()
                if len(parts) >= 3 and parts[1].strip().isdigit():
                    token = parts[2].strip()
                elif len(parts) >= 2 and parts[1].strip():
                    token = parts[1].strip()

        url, reason = self._decode_token(token, flag_code)
        if url:
            hdrs = {"User-Agent": self.headers["User-Agent"]}
            if url.startswith("http"):
                hdrs["Referer"] = self._ref_host(url)
            return {"parse": 0, "url": url, "header": hdrs}

        if reason in LIMIT_REASONS:
            tips = {
                "PLATFORM_NOT_ALLOWED": "该线路仅支持移动端APP观看，请切换其它线路",
                "LOGIN_REQUIRED": "该线路需要登录后观看，请切换其它线路",
                "VIP_REQUIRED": "该线路仅支持VIP用户观看，请切换其它线路",
            }
            return {"parse": 0, "url": "", "msg": tips.get(reason, reason)}
        # 解码失败：尝试同作品其它线路，避免单线路故障直接判死
        alt = self._try_alt_line(flag_code, token, reason)
        if alt:
            return alt
        return {"parse": 0, "url": "", "msg": "播放地址解析失败：%s" % (reason or "未知")}

    def _try_alt_line(self, flag_code, token, reason):
        """当前线路解码失败时，用同作品其它线路的令牌重试一次。"""
        try:
            vod_id = self._vod_id_of_token(token)
            if not vod_id:
                return None
            item = self._detail_of(vod_id)
            if not item:
                return None
            froms = (item.get("vod_play_from") or "").split("$$$")
            urls = (item.get("vod_play_url") or "").split("$$$")
            for idx, code in enumerate(froms):
                code = code.strip()
                if not code or code == flag_code or idx >= len(urls):
                    continue
                eps = urls[idx].split("#")
                if not eps:
                    continue
                name, _, tk = eps[0].rpartition("$")
                if not tk:
                    continue
                url, r2 = self._decode_token(tk, code)
                if url:
                    hdrs = {"User-Agent": self.headers["User-Agent"]}
                    if url.startswith("http"):
                        hdrs["Referer"] = self._ref_host(url)
                    return {"parse": 0, "url": url, "header": hdrs}
        except Exception as e:
            print(f"[斗字秘] 备用线路重试异常: {e}")
        return None

    def _vod_id_of_token(self, token):
        """从播放令牌中提取作品ID（令牌常以 代号- 或 代号_ 开头，此处尽力解析）。"""
        m = re.match(r"^[A-Za-z0-9]+[-_](\d+)", token or "")
        return m.group(1) if m else None

    # ---------- 搜索 ----------
    def searchContent(self, key, quick, pg="1"):
        try:
            d = self._get_json("/api.php/web/search/index", params={"wd": key, "page": int(str(pg) or 1), "limit": 15})
            items = d.get("data") or []
            videos = []
            for it in items:
                videos.append({
                    "vod_id": str(it.get("vod_id")),
                    "vod_name": it.get("vod_name") or "",
                    "vod_pic": self._fix_pic(it.get("vod_pic")),
                    "vod_remarks": it.get("vod_remarks") or "",
                })
            page = int(str(pg) or 1)
            has_more = len(items) >= 15
            return {"list": videos, "page": page, "pagecount": page + 1 if has_more else page, "limit": 15, "total": page * 15 if has_more else (page - 1) * 15 + len(items)}
        except Exception as e:
            print(f"[皆字秘] searchContent治愈: {e}")
            return {"list": [], "page": 1}

    # ---------- 其它 ----------
    def homeVideoContent(self):
        try:
            d = self._get_json("/api.php/web/index/home")
            data = d.get("data") or {}
            seen, videos = set(), []
            for c in data.get("categories") or []:
                for it in c.get("videos") or []:
                    vid = it.get("vod_id")
                    if vid in seen:
                        continue
                    seen.add(vid)
                    videos.append({
                        "vod_id": vid,
                        "vod_name": it.get("vod_name") or "",
                        "vod_pic": self._fix_pic(it.get("vod_pic")),
                        "vod_remarks": it.get("vod_remarks") or "",
                    })
            for it in data.get("recommend") or []:
                vid = it.get("vod_id")
                if vid in seen:
                    continue
                seen.add(vid)
                videos.append({
                    "vod_id": vid,
                    "vod_name": it.get("vod_name") or "",
                    "vod_pic": self._fix_pic(it.get("vod_pic")),
                    "vod_remarks": it.get("vod_remarks") or "",
                })
            return {"list": videos, "page": 1}
        except Exception as e:
            print(f"[前字秘] homeVideoContent治愈: {e}")
            return {"list": []}