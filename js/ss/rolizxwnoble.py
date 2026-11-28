import base64
import html as htmlmod
import json
import re
from datetime import datetime, timedelta
from urllib.parse import quote, unquote, urljoin, urlparse

import requests


class Spider:
    def __init__(self):
        self.default_host = "https://tactactandeye.aissdjuea.buzz"
        self.host = self.default_host
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self.timeout = 20
        self.categories = []
        self._word_arr = ["ask", "act", "and", "bar", "cap", "day", "hit", "eye", "for", "ice"]

    def getDependence(self):
        return []

    def getName(self):
        return "rolizxwnoble"

    def init(self, extend=""):
        try:
            ext = extend.strip() if isinstance(extend, str) else ""
            if ext.startswith("http"):
                self.host = ext.rstrip("/")
            else:
                self.host = self._discover_host() or self.default_host
            self.headers["Referer"] = self.host + "/"
            self.session.headers.update(self.headers)
            home = self._fetch(self.host + "/home/") or self._fetch(self.host + "/")
            self._load_categories(home)
        except Exception as e:
            self._log("init_error", {"err": str(e)})

    def isVideoFormat(self, url):
        if not url:
            return False
        u = str(url).lower()
        return ".m3u8" in u or ".mp4" in u or ".flv" in u or "ac=media" in u

    def manualVideoCheck(self):
        return False

    def destroy(self):
        try:
            self.session.close()
        except Exception:
            pass

    def localProxy(self, param):
        return [404, "text/plain", b"Not Found", {}]

    def action(self, action):
        return {}

    def liveContent(self, url):
        return ""

    def _log(self, action, data=None):
        try:
            msg = {"action": action}
            if data is not None:
                msg["data"] = data
            print(json.dumps(msg, ensure_ascii=False)[:2000])
        except Exception:
            pass

    def _digits_word(self, n):
        s = str(int(n))
        return "".join(self._word_arr[int(c)] for c in s if c.isdigit())

    def _discover_host(self):
        candidates = []
        try:
            d = datetime.utcnow() - timedelta(hours=5)
            month_str = self._digits_word(d.month) if d.month >= 10 else self._word_arr[d.month]
            day_str = self._digits_word(d.day)
            for prefix in ["t", "d", "l"]:
                candidates.append(f"https://{prefix}{month_str}{day_str}.aissdjuea.buzz")
        except Exception:
            pass
        candidates.extend([self.default_host, "https://aissdjuea.buzz", "https://rolizxwnoble.buzz"])
        seen = set()
        for host in candidates:
            host = (host or "").strip().rstrip("/")
            if not host or host in seen:
                continue
            seen.add(host)
            try:
                r = self.session.get(host + "/home/", headers=self.headers, timeout=self.timeout, allow_redirects=True, verify=False)
                text = r.text or ""
                if r.status_code == 200 and ("/detail/" in text or "AI绅士" in text or "/search/" in text):
                    return str(r.url).rstrip("/").split("/home")[0]
            except Exception:
                continue
        return ""

    def _fetch(self, url, headers=None, timeout=None):
        try:
            h = dict(self.headers)
            if isinstance(headers, dict):
                h.update(headers)
            r = self.session.get(url, headers=h, timeout=timeout or self.timeout, allow_redirects=True, verify=False)
            if r.status_code != 200:
                return ""
            r.encoding = r.encoding or "utf-8"
            return r.text or ""
        except Exception as e:
            self._log("fetch_error", {"url": url, "err": str(e)})
            return ""

    def _clean(self, text):
        if not text:
            return ""
        s = htmlmod.unescape(str(text))
        s = re.sub(r"<script[\s\S]*?</script>", " ", s, flags=re.I)
        s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.I)
        s = re.sub(r"<[^>]+>", " ", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s

    def _fix(self, url):
        if not url:
            return ""
        u = str(url).strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("http://") or u.startswith("https://"):
            return u
        if u.startswith("/"):
            return urljoin(self.host + "/", u)
        return urljoin(self.host + "/", u)

    def _load_categories(self, page_text):
        cats = [
            {"type_id": "aidj:AIchengrenduanju", "type_name": "AI短剧"},
            {"type_id": "aidj:AIchengrenmanju", "type_name": "AI漫剧"},
        ]
        seen = set()
        text = page_text or ""
        for href, name_html in re.findall(r'<a[^>]+href="(/search/[^"#]+)"[^>]*>(.*?)</a>', text, re.S | re.I):
            name = self._clean(name_html)
            href = str(href or "").strip()
            if not name or not href:
                continue
            m = re.search(r"/search/([^/]+)/?", href)
            if not m:
                continue
            slug = m.group(1)
            if not slug or slug in seen:
                continue
            # 只取热门搜索词，排除分页模板噪音
            if "-------------" not in slug:
                continue
            word = unquote(slug.split("-", 1)[0])
            if not word or len(word) > 12:
                continue
            seen.add(slug)
            cats.append({"type_id": slug, "type_name": name})
            if len(cats) >= 50:
                break
        if not cats:
            cats = [
                {"type_id": quote("国产") + "-------------", "type_name": "国产"},
                {"type_id": quote("剧情") + "-------------", "type_name": "剧情"},
            ]
        self.categories = cats
        return cats

    def _build_search_url(self, tid, pg=1):
        tid = str(tid or "").strip().strip("/")
        if tid.startswith("aidj:"):
            seg = tid.split(":", 1)[1]
            if pg > 1:
                return self.host + "/aidj/" + seg + "/page/" + str(pg) + "/"
            return self.host + "/aidj/" + seg + "/"
        if not tid:
            tid = quote("国产") + "-------------"
        if "-------------" in tid:
            slug = tid.rstrip("/")
        else:
            slug = quote(tid) + "-------------"
        if pg > 1:
            slug = slug + str(pg) + "/"
        else:
            slug = slug + "/"
        return self.host + "/search/" + slug.lstrip("/")

    def _parse_list(self, page_text):
        items = []
        seen = set()
        text = page_text or ""
        if not text:
            return items
        for href in re.findall(r'href="(/detail/\d+/)"', text):
            m = re.search(r"/detail/(\d+)/", href)
            if not m:
                continue
            vid = m.group(1)
            if not vid or vid in seen:
                continue
            # 卡片标题块：<h4 class="video-title"><a href="...">标题</a>
            title = ""
            tm = re.search(r'<h[1-6][^>]*class="[^"]*video-title[^"]*"[^>]*>\s*<a[^>]+href="'+re.escape(href)+r'"[^>]*>([\s\S]*?)</a>', text, re.I)
            if tm:
                title = self._clean(tm.group(1))
            if not title:
                # 通用：在所有同 href 的 a 标签中取文本长度最合适的
                for am in re.finditer(r'<a[^>]+href="'+re.escape(href)+r'"[^>]*>([\s\S]{0,400}?)</a>', text, re.I):
                    t = self._clean(am.group(1))
                    if t and t not in ("立即播放", "播放", "详情", "收藏") and len(t) <= 80:
                        title = t
                        break
            if not title:
                # 图片 alt 兜底，排除收藏图标
                idx = text.find(href)
                sn = text[max(0, idx-600):idx+1200]
                for alt in re.findall(r'alt="([^"]+)"', sn):
                    alt = self._clean(alt)
                    if alt and alt not in ("收藏", "播放", "封面") and len(alt) <= 80:
                        title = alt
                        break
            if not title:
                continue
            # 封面：<a class="video-cover" href=...><img src=... alt=...>
            pic = ""
            cm = re.search(r'<a[^>]+class="[^"]*video-cover[^"]*"[^>]+href="'+re.escape(href)+r'"[^>]*>[\s\S]{0,500}?<img[^>]+(?:src|data-original|data-src)="([^"]+)"', text, re.I)
            if not cm:
                cm = re.search(r'<img[^>]+alt="[^"]*"[^>]+src="([^"]+)"[^>]*>[\s\S]{0,200}?<a[^>]+href="'+re.escape(href)+r'"', text, re.I)
            if cm:
                pic = self._fix(cm.group(1))
            if not pic:
                idx = text.find(href)
                sn = text[max(0, idx-800):idx+1600]
                for pm in re.finditer(r'(?:src|data-original|data-src)="([^"]+)"', sn, re.I):
                    cand = pm.group(1).strip()
                    if cand and "template" not in cand and "loading" not in cand.lower() and not cand.startswith("data:"):
                        pic = self._fix(cand)
                        break
            remarks = ""
            idx2 = text.find('<a href="'+href+'"', text.find(href)+1)
            if idx2 < 0:
                idx2 = text.find(href)
            sn2 = text[max(0, idx2-200):idx2+1500]
            rm = re.search(r'<div[^>]*class="[^"]*video-publish[^"]*"[^>]*>([\s\S]*?)</div>', sn2, re.I)
            if rm:
                remarks = self._clean(rm.group(1))
            seen.add(vid)
            items.append({"vod_id": vid, "vod_name": title, "vod_pic": pic, "vod_remarks": remarks})
        return items

    def homeContent(self, filter):
        try:
            text = self._fetch(self.host + "/home/") or self._fetch(self.host + "/")
            if text:
                self._load_categories(text)
            filters = {}
            # 站点无原生筛选，提供兼容性年份过滤占位（categoryContent 本地消费）
            year_values = [{"n": "全部", "v": ""}] + [{"n": str(y), "v": str(y)} for y in range(datetime.now().year, 2018, -1)]
            for c in self.categories:
                tid = str(c.get("type_id", ""))
                if tid and not tid.startswith("aidj:"):
                    filters[tid] = [{"key": "year", "name": "年份", "value": year_values}]
            return {"class": self.categories, "filters": filters}
        except Exception as e:
            self._log("home_error", {"err": str(e)})
            return {"class": self.categories, "filters": {}}

    def homeVideoContent(self):
        text = self._fetch(self.host + "/home/") or self._fetch(self.host + "/")
        return {"list": self._parse_list(text)[:30]}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg) if pg else 1
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        ext = extend if isinstance(extend, dict) else {}
        year = str(ext.get("year", "") or "").strip()
        # 可扩展：若 extend 传入 keyword/tag，优先使用
        keyword = str(ext.get("keyword", "") or ext.get("wd", "") or "").strip()
        real_tid = keyword if keyword else str(tid or "").strip()
        url = self._build_search_url(real_tid, pg)
        text = self._fetch(url)
        items = self._parse_list(text)
        if year:
            # 站点无年份筛选，做本地标题/备注弱过滤；为空则保留原列表避免空页
            filtered = [x for x in items if year in str(x.get("vod_name", "")) or year in str(x.get("vod_remarks", ""))]
            if filtered:
                items = filtered
        pagecount = pg + 1 if len(items) > 0 else pg
        return {"list": items, "page": pg, "pagecount": pagecount, "limit": len(items), "total": 0}

    def _parse_play_links(self, page_text, base_url):
        links = []
        seen = set()
        for href, label in re.findall(r'<a[^>]+href="(/play/[^"]+)"[^>]*>([\s\S]*?)</a>', page_text or "", re.S | re.I):
            full = self._fix(href)
            if not full or full in seen:
                continue
            seen.add(full)
            name = self._clean(label) or "播放"
            if len(name) > 40:
                name = "播放"
            links.append((name, full))
        if not links:
            m = re.search(r"/detail/(\d+)/", base_url or "")
            if m:
                links.append(("立即播放", self.host + f"/play/{m.group(1)}-1-1/"))
        return links

    def _parse_episodes(self, vid):
        play_url = self.host + f"/play/{vid}-1-1/"
        text = self._fetch(play_url)
        groups = []
        if not text:
            return [("播放", [("立即播放", play_url)])]
        blocks = re.findall(r'<div[^>]*class="[^"]*vp-episode-list[^"]*"[^>]*>(.*?)</div>', text, re.I | re.S)
        if not blocks:
            blocks = [text]
        seen_block = set()
        for bi, blk in enumerate(blocks):
            eps = []
            seen = set()
            for href, name in re.findall(r'<a[^>]+href="(/play/[^"]+)"[^>]*>(.*?)</a>', blk, re.I | re.S):
                full = self._fix(href)
                nm = self._clean(name) or "播放"
                if len(nm) > 20:
                    nm = "播放"
                if not full or full in seen:
                    continue
                seen.add(full)
                eps.append((nm, full))
            if not eps:
                continue
            key = tuple(u for _, u in eps)
            if key in seen_block:
                continue
            seen_block.add(key)
            gname = f"线路{bi + 1}" if len(blocks) > 1 else "播放"
            groups.append((gname, eps))
        if not groups:
            groups = [("播放", [("立即播放", play_url)])]
        return groups

    def detailContent(self, ids):
        try:
            vid = ""
            if isinstance(ids, (list, tuple)):
                vid = str(ids[0]) if ids else ""
            else:
                vid = str(ids or "")
            vid = vid.strip().strip("/")
            # 支持传完整URL
            if vid.startswith("http"):
                m = re.search(r"/detail/(\d+)/", vid)
                if m:
                    vid = m.group(1)
            if not vid.isdigit():
                m = re.search(r"(\d+)", vid)
                vid = m.group(1) if m else vid
            if not vid:
                return {"list": []}
            url = self.host + f"/detail/{vid}/"
            page_text = self._fetch(url)
            if not page_text:
                return {"list": []}
            title = vid
            m = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", page_text, re.I)
            if m:
                title = self._clean(m.group(1)) or title
            if title == vid:
                mt = re.search(r"<title>([\s\S]*?)</title>", page_text, re.I)
                if mt:
                    title = self._clean(mt.group(1)).split("-")[0].strip() or title
            cover = ""
            for pat in [
                r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"',
                r'<meta[^>]+name="twitter:image"[^>]+content="([^"]+)"',
                r'data-original="([^"]+)"',
            ]:
                mm = re.search(pat, page_text, re.I)
                if mm:
                    cover = self._fix(mm.group(1))
                    if cover:
                        break
            desc = ""
            dm = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', page_text, re.I)
            if dm:
                desc = self._clean(dm.group(1))
            groups = self._parse_episodes(vid)
            froms = []
            urls = []
            for gname, eps in groups:
                froms.append(gname)
                urls.append("#".join(f"{nm}${u}" for nm, u in eps))
            vod = {
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": cover,
                "type_name": "",
                "vod_year": "",
                "vod_area": "",
                "vod_remarks": "",
                "vod_actor": "",
                "vod_director": "",
                "vod_content": desc,
                "vod_play_from": "$$$".join(froms) if froms else "rolizxwnoble",
                "vod_play_url": "$$$".join(urls) if urls else f"立即播放${self.host}/play/{vid}-1-1/",
            }
            return {"list": [vod]}
        except Exception as e:
            self._log("detail_error", {"err": str(e)})
            return {"list": []}

    def _get_player_data(self, play_page_text):
        if not play_page_text:
            return {}
        for pat in [
            r"var\s+player_data\s*=\s*(\{.*?\})\s*(?:;|</script>)",
            r"player_data\s*=\s*(\{.*?\})\s*(?:;|</script>)",
        ]:
            m = re.search(pat, play_page_text, re.S | re.I)
            if not m:
                continue
            raw = m.group(1).strip()
            try:
                return json.loads(raw)
            except Exception:
                try:
                    # 简单修复单引号/尾逗号不做复杂处理，失败则忽略
                    return json.loads(raw.replace("'", "\""))
                except Exception:
                    continue
        return {}

    def _decode_player_url(self, player_data):
        url = str((player_data or {}).get("url", "") or "").strip()
        enc = str((player_data or {}).get("encrypt", "0") or "0").strip()
        if not url:
            return ""
        try:
            if enc == "1":
                return unquote(url)
            if enc == "2":
                try:
                    pad = (-len(url)) % 4
                    url2 = url + ("=" * pad)
                    b = base64.b64decode(url2)
                except Exception:
                    b = base64.b64decode(url)
                return unquote(b.decode("utf-8", errors="ignore"))
        except Exception:
            return url
        return url

    def _parse_huangguo(self, play_url, referer_url):
        # play_url like "9700|1"
        m = re.match(r"^(\d+)\|(\d+)$", str(play_url or "").strip())
        if not m:
            return ""
        vid, ep = m.group(1), m.group(2)
        api = f"{self.host}/huangguo.php?ac=play&id={quote(vid)}&ep={quote(ep)}&_={int(datetime.now().timestamp()*1000)}"
        headers = dict(self.headers)
        headers["Referer"] = referer_url or (self.host + "/")
        headers["X-Requested-With"] = "XMLHttpRequest"
        headers["Accept"] = "application/json, text/plain, */*"
        try:
            r = self.session.get(api, headers=headers, timeout=self.timeout, verify=False)
            if r.status_code != 200:
                return ""
            data = r.json()
            if not isinstance(data, dict) or str(data.get("code")) != "1":
                return ""
            media = str(data.get("url", "") or "").strip()
            if not media:
                return ""
            media = self._fix(media)
            # 站点返回 /huangguo.php?ac=media&t=... 代理m3u8
            if "ac=media" in media or self.isVideoFormat(media):
                return media
        except Exception as e:
            self._log("hg_play_error", {"err": str(e)})
        return ""

    def _extract_media_from_text(self, text):
        if not text:
            return ""
        patterns = [
            r'(https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*)',
            r'(https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*)',
            r'(https?://[^\s"\'<>]+\.flv[^\s"\'<>]*)',
            r'(/huangguo\.php\?ac=media[^\s"\'<>]*)',
        ]
        for p in patterns:
            m = re.search(p, text, re.I)
            if m:
                return self._fix(m.group(1))
        return ""

    def playerContent(self, flag, id, vipFlags):
        try:
            play_input = ""
            if isinstance(id, (list, tuple)):
                play_input = str(id[0]) if id else ""
            else:
                play_input = str(id or "")
            play_input = play_input.strip()
            if not play_input:
                return {"parse": 0, "url": "", "header": {}}
            # 直接媒体链接
            if self.isVideoFormat(play_input) and "/play/" not in play_input:
                headers = dict(self.headers)
                headers["Referer"] = self.host + "/"
                return {"parse": 0, "url": play_input, "header": headers}

            play_url = self._fix(play_input) if play_input.startswith("/") or play_input.startswith("http") else play_input
            page_text = ""
            if play_url.startswith("http"):
                page_text = self._fetch(play_url, headers={"Referer": self.host + "/"})

            # 先尝试从 player_data 解析 huangguo
            pdata = self._get_player_data(page_text)
            if pdata:
                pfrom = str(pdata.get("from", "") or "").lower()
                decoded = self._decode_player_url(pdata)
                if decoded:
                    if self.isVideoFormat(decoded):
                        headers = dict(self.headers)
                        headers["Referer"] = play_url or self.host + "/"
                        return {"parse": 0, "url": self._fix(decoded), "header": headers}
                    if pfrom == "huangguo" and "|" in decoded:
                        media = self._parse_huangguo(decoded, play_url)
                        if media:
                            headers = dict(self.headers)
                            headers["Referer"] = play_url or self.host + "/"
                            headers["Origin"] = self.host
                            return {"parse": 0, "url": media, "header": headers}
                    # encrypt=2 可能已给出直链或可拼地址
                    media2 = self._extract_media_from_text(decoded)
                    if media2:
                        headers = dict(self.headers)
                        headers["Referer"] = play_url or self.host + "/"
                        return {"parse": 0, "url": media2, "header": headers}

            # 页面静态媒体
            media = self._extract_media_from_text(page_text)
            if media:
                headers = dict(self.headers)
                headers["Referer"] = play_url or self.host + "/"
                return {"parse": 0, "url": media, "header": headers}

            # 兜底嗅探
            if play_url.startswith("http"):
                headers = dict(self.headers)
                headers["Referer"] = self.host + "/"
                return {"parse": 1, "url": play_url, "header": headers}
            return {"parse": 0, "url": "", "header": {}}
        except Exception as e:
            self._log("player_error", {"err": str(e)})
            target = id if isinstance(id, str) else ""
            if target.startswith("http"):
                return {"parse": 1, "url": target, "header": dict(self.headers)}
            return {"parse": 0, "url": "", "header": {}}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg_i = int(pg) if str(pg).strip().isdigit() else 1
        except Exception:
            pg_i = 1
        if pg_i < 1:
            pg_i = 1
        kw = str(key or "").strip()
        if not kw:
            return {"list": [], "page": pg_i}
        # 站点搜索格式：/search/{kw}-------------{pg}/
        slug = quote(kw) + "-------------"
        if pg_i > 1:
            slug = slug + str(pg_i) + "/"
        url = self.host + "/search/" + slug
        text = self._fetch(url)
        items = self._parse_list(text)
        pagecount = pg_i + 1 if len(items) > 0 else pg_i
        return {"list": items, "page": pg_i, "pagecount": pagecount, "limit": len(items), "total": 0}

    def searchContentPage(self, key, quick, pg="1"):
        return self.searchContent(key, quick, pg)
