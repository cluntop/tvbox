# -*- coding: utf-8 -*-
# 多多视频 - duoduosdf12223234334.top
# Vue SPA + 苹果CMS API + protobuf 播放解码
import hashlib
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from urllib.parse import quote

sys.path.append('..')
from base.spider import Spider


class Spider(Spider):

    def getName(self):
        return "多多视频"

    def init(self, extend=""):
        self.host = "https://duoduosdf12223234334.top"
        self.api = f"{self.host}/api.php/web"
        self.ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        self.web_sign = "ddtvf65f3a83d6d9ad6f"
        self.x_client = "8f3d2a1c7b6e5d4c9a0b1f2e3d4c5b6a"
        self._type_map = {"1": "电影", "2": "剧集", "3": "动漫", "4": "综艺"}
        self._decode_reason = ""
        self._ssl_ctx = ssl.create_default_context()
        self._ssl_ctx.check_hostname = False
        self._ssl_ctx.verify_mode = ssl.CERT_NONE

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(url) and (".m3u8" in url.lower() or ".mp4" in url.lower())

    def manualVideoCheck(self):
        return False

    def action(self, action):
        return {}

    def destroy(self):
        pass

    DEV = "com.web.player"
    ID = "WF-2c064bc5b3400788f31b848849bc3a60f835423ba2dfe69d7ea93974c216e4f2"
    SK = "WEB-50a8e9c84a1dc05669a692ded99a2dac46527229e607a7be15db88dbc59059d1"

    def _proto_varint(self, n):
        out = bytearray()
        while True:
            x = n & 0x7f
            n >>= 7
            if n:
                out.append(x | 0x80)
            else:
                out.append(x)
                break
        return bytes(out)

    def _proto_bytes(self, field, data):
        return self._proto_varint((field << 3) | 2) + self._proto_varint(len(data)) + data

    def _proto_varint_field(self, field, value):
        return self._proto_varint(field << 3) + self._proto_varint(value)

    def _build_decode_request(self, token, play_from, ts_ms, nonce_hex):
        sign = hashlib.sha256(
            ("finger=%s&id=%s&nonce=%s&sk=%s&time=%d&v=1" % (self.ID, self.DEV, nonce_hex, self.SK, ts_ms)).encode()
        ).hexdigest().upper()
        req = b""
        req += self._proto_bytes(1, token.encode())
        req += self._proto_bytes(2, play_from.encode())
        req += self._proto_varint_field(3, ts_ms)
        req += self._proto_bytes(4, nonce_hex.encode())
        req += self._proto_bytes(5, sign.encode())
        req += self._proto_bytes(6, self.DEV.encode())
        req += self._proto_varint_field(7, 1)
        return req

    def _parse_decode_response(self, data):
        result = {}
        i = 0
        n = len(data)
        while i < n:
            key = 0
            shift = 0
            while True:
                if i >= n:
                    raise ValueError("decode response truncated")
                b = data[i]
                i += 1
                key |= (b & 0x7f) << shift
                shift += 7
                if not (b & 0x80):
                    break
            field = key >> 3
            wire = key & 7
            if wire == 0:
                val = 0
                shift = 0
                while True:
                    if i >= n:
                        raise ValueError("decode response truncated")
                    b = data[i]
                    i += 1
                    val |= (b & 0x7f) << shift
                    shift += 7
                    if not (b & 0x80):
                        break
                result[field] = val
            elif wire == 2:
                ln = 0
                shift = 0
                while True:
                    if i >= n:
                        raise ValueError("decode response truncated")
                    b = data[i]
                    i += 1
                    ln |= (b & 0x7f) << shift
                    shift += 7
                    if not (b & 0x80):
                        break
                if i + ln > n:
                    raise ValueError("decode response truncated")
                result[field] = data[i:i + ln]
                i += ln
            elif wire == 1:
                if i + 8 > n:
                    raise ValueError("decode response truncated")
                result[field] = data[i:i + 8]
                i += 8
            elif wire == 5:
                if i + 4 > n:
                    raise ValueError("decode response truncated")
                result[field] = data[i:i + 4]
                i += 4
            else:
                raise ValueError("unsupported protobuf wire type %d" % wire)
        return result

    def _decode_fields(self, fields):
        code = fields.get(1, 0)
        msg = fields.get(4, b"")
        if isinstance(msg, bytes):
            msg = msg.decode('utf-8', errors='replace')
        url = fields.get(3)
        if code == 1 and url:
            return url.decode('utf-8', errors='replace'), ""
        reason = fields.get(2)
        if isinstance(reason, bytes):
            reason = reason.decode('utf-8', errors='replace')
        if code == 0 and reason in ("PLATFORM_NOT_ALLOWED", "LOGIN_REQUIRED", "VIP_REQUIRED"):
            return "", reason
        if code == 0 and reason:
            return "", reason
        return "", msg or "decode code %s" % code

    def _decode_url(self, token, play_from):
        last_error = ""
        last_reason = ""
        self._decode_reason = ""
        for attempt in range(3):
            try:
                ts_ms = int(time.time() * 1000)
                nonce_hex = os.urandom(16).hex()
                body = self._build_decode_request(token, play_from, ts_ms, nonce_hex)
                req = urllib.request.Request(f"{self.api}/decode/url", data=body, method='POST')
                req.add_header("Content-Type", "application/x-protobuf")
                req.add_header("Accept", "application/x-protobuf")
                req.add_header("User-Agent", self.ua)
                req.add_header("X-Client", self.x_client)
                req.add_header("web-sign", self.web_sign)
                resp = urllib.request.urlopen(req, timeout=20, context=self._ssl_ctx)
                fields = self._parse_decode_response(resp.read())
                real, reason = self._decode_fields(fields)
                if real:
                    return real
                last_reason = reason
                last_error = reason
                if reason in ("PLATFORM_NOT_ALLOWED", "LOGIN_REQUIRED", "VIP_REQUIRED"):
                    break
            except Exception as e:
                last_error = str(e)
            if attempt < 2:
                time.sleep(0.5)
        print(f'decode_url error: {last_error}')
        self._decode_reason = last_reason
        return ""

    def _get_json(self, path):
        try:
            req = urllib.request.Request(self.api + path)
            req.add_header("User-Agent", self.ua)
            req.add_header("Accept", "application/json")
            req.add_header("X-Client", self.x_client)
            req.add_header("web-sign", self.web_sign)
            resp = urllib.request.urlopen(req, timeout=20, context=self._ssl_ctx)
            data = json.loads(resp.read().decode('utf-8', errors='replace'))
            if data.get("code") != 200:
                raise ValueError(data.get("msg") or "API code %s" % data.get("code"))
            return data
        except Exception as e:
            print(f'API error: {e}')
            return None

    def _item(self, video):
        return {
            "vod_id": str(video.get("vod_id", "")),
            "vod_name": str(video.get("vod_name", "")),
            "vod_pic": str(video.get("vod_pic", "")),
            "vod_remarks": str(video.get("vod_remarks", "")),
        }

    def homeContent(self, filter):
        result = {"class": [], "filters": {}, "list": []}
        data = self._get_json("/index/home")
        if not data:
            return result
        home = data.get("data") or {}
        categories = home.get("categories") or []
        for cat in categories:
            result["class"].append({
                "type_name": str(cat.get("type_name", "")),
                "type_id": str(cat.get("type_id", "")),
            })
        result["filters"] = self._build_filters()
        seen = set()
        for cat in categories:
            for video in cat.get("videos") or []:
                item = self._item(video)
                if item["vod_id"] and item["vod_id"] not in seen:
                    seen.add(item["vod_id"])
                    result["list"].append(item)
        for video in home.get("recommend") or []:
            item = self._item(video)
            if item["vod_id"] and item["vod_id"] not in seen:
                seen.add(item["vod_id"])
                result["list"].append(item)
        return result

    def homeVideoContent(self):
        return {"list": self.homeContent(False)["list"]}

    def _years(self, start):
        years = [{"n": "全部", "v": ""}]
        years.extend({"n": str(year), "v": str(year)} for year in range(int(time.localtime().tm_year), int(start) - 1, -1))
        return years

    def _area_values(self, values):
        return [{"n": "全部", "v": ""}] + [{"n": value, "v": value} for value in values]

    def _build_filters(self):
        movie_class = ["动作", "喜剧", "爱情", "科幻", "恐怖", "悬疑", "犯罪", "战争", "动画", "冒险", "历史", "灾难", "纪录", "剧情"]
        tv_class = ["爱情", "古装", "武侠", "历史", "家庭", "喜剧", "悬疑", "犯罪", "战争", "奇幻", "科幻", "恐怖"]
        variety_class = ["真人秀", "音乐", "脱口秀", "歌舞", "爱情"]
        anime_class = ["冒险", "奇幻", "科幻", "武侠", "悬疑"]
        movie_area = ["大陆", "香港", "台湾", "美国", "日本", "韩国", "泰国", "印度", "英国", "法国", "德国", "加拿大", "西班牙", "意大利", "澳大利亚", "亚太"]
        tv_area = ["大陆", "香港", "台湾", "美国", "日本", "韩国", "泰国", "英国"]
        variety_area = ["大陆", "香港", "台湾", "美国", "日本", "韩国"]
        anime_area = ["大陆", "日本", "欧美"]
        sorts = [
            {"n": "人气", "v": "hits"},
            {"n": "最新", "v": "time"},
            {"n": "评分", "v": "score"},
            {"n": "年份", "v": "year"},
        ]

        def rows(classes, areas, years):
            return [
                {"key": "class", "name": "类型", "value": [{"n": "全部", "v": ""}] + [{"n": value, "v": value} for value in classes]},
                {"key": "area", "name": "地区", "value": self._area_values(areas)},
                {"key": "sort", "name": "排序", "value": sorts},
                {"key": "year", "name": "年份", "value": years},
            ]

        return {
            "1": rows(movie_class, movie_area, self._years(2016) + [{"n": "2015-2011", "v": "2015-2011"}, {"n": "2010-2000", "v": "2010-2000"}, {"n": "90年代", "v": "90年代"}, {"n": "80年代", "v": "80年代"}, {"n": "更早", "v": "更早"}]),
            "2": rows(tv_class, tv_area, self._years(2021) + [{"n": "2020-2016", "v": "2020-2016"}, {"n": "2015-2011", "v": "2015-2011"}, {"n": "2010-2000", "v": "2010-2000"}, {"n": "更早", "v": "更早"}]),
            "3": rows(anime_class, anime_area, self._years(2011) + [{"n": "更早", "v": "更早"}]),
            "4": rows(variety_class, variety_area, self._years(2011) + [{"n": "更早", "v": "更早"}]),
        }

    def categoryContent(self, tid, pg, filter, extend):
        page = max(1, int(pg or 1))
        extend = extend if isinstance(extend, dict) else {}
        type_name = self._type_map.get(str(tid), str(tid))
        params = {"type_name": type_name, "page": page, "sort": str(extend.get("sort") or "hits")}
        for key in ("class", "area", "year"):
            value = str(extend.get(key) or "")
            if value and value != "全部":
                params[key] = value
        data = self._get_json("/filter/vod?" + urllib.parse.urlencode(params))
        if not data:
            return {"list": [], "page": page, "pagecount": 1, "limit": 24, "total": 0, "msg": "分类接口请求失败"}
        items = data.get("data") if isinstance(data.get("data"), list) else []
        limit = int(data.get("limit") or len(items) or 24)
        page_count = int(data.get("pageCount") or 1)
        total = int(data.get("total") or len(items))
        if page > page_count and not items:
            return {"list": [], "page": page, "pagecount": page_count, "limit": limit, "total": total, "msg": "分类页码越界"}
        page_count = max(page_count, page if items else 1)
        return {
            "list": [self._item(video) for video in items],
            "page": int(data.get("page") or page),
            "pagecount": page_count,
            "limit": limit,
            "total": total,
        }

    def _detail_data(self, vod_id):
        data = self._get_json("/vod/get_detail?vod_id=" + quote(str(vod_id), safe=""))
        if not data:
            return None
        values = data.get("data")
        if isinstance(values, list):
            return data, values[0] if values else None
        if isinstance(values, dict):
            return data, values
        return data, None

    def _parse_lines(self, vod):
        froms = str(vod.get("vod_play_from") or "").split("$$$")
        urls = str(vod.get("vod_play_url") or "").split("$$$")
        lines = []
        for index, code in enumerate(froms):
            code = code.strip()
            if index >= len(urls) or not code or not urls[index]:
                continue
            episodes = []
            for episode in urls[index].split("#"):
                parts = episode.rsplit("$", 1)
                if len(parts) != 2 or not parts[0] or not parts[1]:
                    continue
                name = parts[0].strip().replace("$", "＄").replace("#", "＃")
                episodes.append((name, parts[1].strip()))
            if episodes:
                lines.append((code, episodes))
        return lines

    def _split_lines(self, vod, player_map, vod_id):
        play_from = []
        play_url = []
        for source_index, (code, episodes) in enumerate(self._parse_lines(vod)):
            values = []
            for episode_index, (name, _token) in enumerate(episodes, 1):
                values.append("%s$%s|%d|%d" % (name, vod_id, source_index, episode_index))
            play_from.append(player_map.get(code, code))
            play_url.append("#".join(values))
        return play_from, play_url

    def detailContent(self, ids):
        result = {"list": []}
        for vod_id in ids or []:
            data, vod = self._detail_data(vod_id)
            if not vod:
                continue
            player_map = {}
            for player in data.get("vodplayer") or []:
                code = str(player.get("from") or "")
                if code:
                    player_map[code] = str(player.get("show") or code)
            play_from, play_url = self._split_lines(vod, player_map, vod_id)
            content = re.sub(r'<[^>]+>', '', str(vod.get("vod_content") or "")).strip()
            result["list"].append({
                "vod_id": str(vod.get("vod_id", vod_id)),
                "vod_name": str(vod.get("vod_name", "")),
                "vod_pic": str(vod.get("vod_pic", "")),
                "vod_director": str(vod.get("vod_director", "")),
                "vod_actor": str(vod.get("vod_actor", "")),
                "vod_year": str(vod.get("vod_year", "")),
                "vod_area": str(vod.get("vod_area", "")),
                "vod_class": str(vod.get("vod_class", "")),
                "vod_content": content,
                "vod_remarks": str(vod.get("vod_remarks", "")),
                "vod_play_from": "$$$".join(play_from),
                "vod_play_url": "$$$".join(play_url),
            })
        return result

    def searchContent(self, key, quick, pg="1"):
        page = max(1, int(pg or 1))
        query = str(key or "").strip()
        if not query:
            return {"list": [], "page": page, "pagecount": 1, "limit": 15, "total": 0}
        params = {"wd": query, "page": page, "limit": 15}
        data = self._get_json("/search/index?" + urllib.parse.urlencode(params))
        if not data:
            return {"list": [], "page": page, "pagecount": 1, "limit": 15, "total": 0, "msg": "搜索接口请求失败"}
        items = data.get("data") if isinstance(data.get("data"), list) else []
        limit = int(data.get("limit") or len(items) or 15)
        page_count = int(data.get("pageCount") or 1)
        total = int(data.get("total") or len(items))
        if page > page_count and not items:
            return {"list": [], "page": page, "pagecount": page_count, "limit": limit, "total": total, "msg": "搜索页码越界"}
        page_count = max(page_count, page if items else 1)
        return {
            "list": [self._item(video) for video in items],
            "page": int(data.get("page") or page),
            "pagecount": page_count,
            "limit": limit,
            "total": total,
        }

    def playerContent(self, flag, pid, vipFlags):
        parts = str(pid or "").split("|", 2)
        if len(parts) != 3:
            return {"parse": 0, "url": "", "msg": "无效的播放 ID"}
        vod_id, source_index, episode_index = parts
        try:
            source_index = int(source_index)
            episode_index = int(episode_index)
        except ValueError:
            return {"parse": 0, "url": "", "msg": "无效的播放 ID"}
        data, vod = self._detail_data(vod_id)
        if not vod:
            return {"parse": 0, "url": "", "msg": "详情接口请求失败"}
        lines = self._parse_lines(vod)
        if not (0 <= source_index < len(lines)):
            return {"parse": 0, "url": "", "msg": "无效的播放线路序号"}
        source_code, episodes = lines[source_index]
        if not (1 <= episode_index <= len(episodes)):
            return {"parse": 0, "url": "", "msg": "无效的播放集数序号"}
        token = episodes[episode_index - 1][1]
        real = self._decode_url(token, source_code)
        if real:
            headers = {"User-Agent": self.ua}
            if source_code == "PAN1":
                headers.update({"X-Client": self.x_client, "web-sign": self.web_sign, "Referer": self.host + "/"})
            return {
                "parse": 0,
                "url": real,
                "header": headers,
            }
        reason = self._decode_reason
        if reason == "PLATFORM_NOT_ALLOWED":
            return {"parse": 0, "url": "", "msg": "该线路仅支持移动端 APP 观看"}
        if reason == "LOGIN_REQUIRED":
            return {"parse": 0, "url": "", "msg": "该线路需要登录后观看"}
        if reason == "VIP_REQUIRED":
            return {"parse": 0, "url": "", "msg": "该线路仅支持 VIP 用户观看"}
        if reason and source_code == "PAN1":
            return {"parse": 0, "url": "", "msg": reason}
        if source_code == "PAN1":
            return {"parse": 0, "url": "", "msg": "PAN1 播放地址解析失败，请稍后重试"}
        if source_code == "CO4K":
            return {"parse": 0, "url": "", "msg": "该线路仅支持移动端 APP 观看"}
        fallback = "%s/play/%s#sid=%s&nid=%d" % (self.host, quote(str(vod_id), safe=""), quote(source_code, safe=""), episode_index)
        return {
            "parse": 1,
            "jx": 0,
            "url": fallback,
            "header": {"User-Agent": self.ua, "Referer": self.host},
        }

    def localProxy(self, params):
        return [404, "text/plain", b"Not Found", {}]
