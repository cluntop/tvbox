# coding = utf-8
#!/usr/bin/python

import sys
import os
import json
import time
import base64
import hashlib
import random
import urllib.parse
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5
from base.spider import Spider as BaseSpider

sys.path.append('..')

class Spider(BaseSpider):
 # ---------- 站点常量 ----------
 HOSTS = [
  'https://apinew.uozvr.com',
  'https://api.w32z7vtd.com',
  'https://api.6a7nnf7.com',
  'https://api.umygrx3.com',
  'https://api.rmedphk.com',
  'https://apinew.qksov.com',
  'https://apinew.qwepe.com',
  'https://gzapi.45366fut.com',
  'https://gzapi.n55zw7th.com',
  'https://gzapi.tt9butrf.com',
  'https://gzapi.unggfd5u.com',
  'https://api.27yyukw.com',
  'https://api.2xvd33x.com',
  'https://api.wsz9yan.com',
 ]

 AES_KEY = 'OITxa5OqAYjhswxx'
 AES_IV = 'rCMNwZASNBKZ8mXV'
 DEVICE_OLD_KEY = "aLFBMWpxBrIDAD1Si/KVvm41"

 RSA_PUBLIC_KEY = "MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDUM5+/y8sPsWkd1/RQS64X259EUwxFXFE5HlA65MqrxnPs0JqoSRojSDy5QhwvROlaD6TwRQHKMY2OAZ6SnQeUJsChTEFIR9qUkwrs3/MVUMxjsv6JS6Oe/juclyJGTgVmDhB55EafXsD0SQYVj/QXXsxR6ewR5E2kL52yAAD4yQIDAQAB"
 RSA_PRIVATE_KEY = """-----BEGIN RSA PRIVATE KEY-----
MIICdgIBADANBgkqhkiG9w0BAQEFAASCAmAwggJcAgEAAoGAe6hKrWLi1zQmjTT1
ozbE4QdFeJGNxubxld6GrFGximxfMsMB6BpJhpcTouAqywAFppiKetUBBbXwYsYU
1wNr648XVmPmCMCy4rY8vdliFnbMUj086DU6Z+/oXBdWU3/b1G0DN3E9wULRSwcK
ZT3wj/cCI1vsCm3gj2R5SqkA9Y0CAwEAAQKBgAJH+4CxV0/zBVcLiBCHvSANm0l7
HetybTh/j2p0Y1sTXro4ALwAaCTUeqdBjWiLSo9lNwDHFyq8zX90+gNxa7c5EqcW
V9FmlVXr8VhfBzcZo1nXeNdXFT7tQ2yah/odtdcx+vRMSGJd1t/5k5bDd9wAvYdI
DblMAg+wiKKZ5KcdAkEA1cCakEN4NexkF5tHPRrR6XOY/XHfkqXxEhMqmNbB9U34
saTJnLWIHC8IXys6Qmzz30TtzCjuOqKRRy+FMM4TdwJBAJQZFPjsGC+RqcG5UvVM
iMPhnwe/bXEehShK86yJK/g/UiKrO87h3aEu5gcJqBygTq3BBBoH2md3pr/W+hUM
WBsCQQChfhTIrdDinKi6lRxrdBnn0Ohjg2cwuqK5zzU9p/N+S9x7Ck8wUI53DKm8
jUJE8WAG7WLj/oCOWEh+ic6NIwTdAkEAj0X8nhx6AXsgCYRql1klbqtVmL8+95KZ
K7PnLWG/IfjQUy3pPGoSaZ7fdquG8bq8oyf5+dzjE/oTXcByS+6XRQJAP/5ciy1b
L3NhUhsaOVy55MHXnPjdcTX0FaLi+ybXZIfIQ2P4rb19mVq1feMbCXhz+L1rG8oa
t5lYKfpe8k83ZA==
-----END RSA PRIVATE KEY-----"""

 PLAY_UA = 'Lavf/57.83.100'
 # 签名后缀盐值（原码为 *&zvdvdvddbfikkkumtmdwqppp?|4Y!s!2br，实测有效）
 SIGN_SALT = "*&zvdvdvddbfikkkumtmdwqppp?|4Y!s!2br"

 PAGE_SIZE = 30

 # 进程内复用，避免每次 init 重复注册设备
 _STATE = {'host_index': 0, 'device_id': '', 'device_key': '', 'token': '', 'token_id': '', 'registered': False}
 _STATE_FILE = ''  # 首次使用时按运行环境解析（见 _state_path）

 def __init__(self):
  self.name = "瓜子影视"
  self.host_index = 0
  self.host = self.HOSTS[0]
  self.deviceId = ''
  self.deviceKey = ''
  self.token = ''
  self.token_id = ''
  self.registered = False
  self.header = {}
  self.cache = {}
  self.cache_timeout = 300

 # ---------- 生命周期 ----------
 def getName(self):
  return self.name

 def init(self, extend=''):
  try:
   self._restore_state()
   self.header = self._build_header()
  except Exception as e:
   print(f"[瓜子] init 异常: {e}")

 def destroy(self):
  pass

 # ---------- 状态持久化 ----------
 @classmethod
 def _state_path(cls):
  """首次使用时解析可写临时目录；桌面/沙盒/Android 容器下的临时目录各不相同"""
  if cls._STATE_FILE:
   return cls._STATE_FILE
  path = ''
  try:
   import tempfile
   base = tempfile.gettempdir() or ''
   if base and os.path.isdir(base):
    path = os.path.join(base, 'guazi_auth_state.json')
  except Exception:
   path = ''
  cls._STATE_FILE = path
  return path

 def _restore_state(self):
  st = self._STATE
  # 先尝试从文件恢复（跨进程复用同一设备身份，减少注册次数）
  if not st.get('device_id'):
   state_path = self._state_path()
   if state_path:
    try:
     with open(state_path, 'r', encoding='utf-8') as f:
      data = json.load(f) or {}
     if data.get('device_id') and data.get('device_key'):
      st['device_id'] = str(data['device_id'])
      st['device_key'] = str(data['device_key'])
      st['token'] = str(data.get('token') or '')
      st['token_id'] = str(data.get('token_id') or '')
      st['registered'] = bool(data.get('registered'))
      st['host_index'] = int(data.get('host_index') or 0)
    except Exception:
     pass

  if not st.get('device_id'):
   st['device_id'] = str(864150060000000 + random.randint(0, 9999))
   st['device_key'] = ''.join(random.choices('0123456789ABCDEF', k=40))
   st['token'] = ''
   st['token_id'] = ''
   st['registered'] = False

  self.deviceId = st['device_id']
  self.deviceKey = st['device_key']
  self.token = st.get('token') or ''
  self.token_id = st.get('token_id') or ''
  self.registered = bool(st.get('registered'))
  self.host_index = int(st.get('host_index') or 0) % len(self.HOSTS)
  self.host = self.HOSTS[self.host_index]

 def _save_state(self):
  st = self._STATE
  st['device_id'] = self.deviceId
  st['device_key'] = self.deviceKey
  st['token'] = self.token
  st['token_id'] = self.token_id
  st['registered'] = self.registered
  st['host_index'] = self.host_index
  state_path = self._state_path()
  if not state_path:
   return
  try:
   with open(state_path, 'w', encoding='utf-8') as f:
    json.dump(st, f, ensure_ascii=False)
  except Exception:
   pass

 # ---------- 请求头 ----------
 def _build_header(self):
  return {
   'User-Agent': self.PLAY_UA,
   'code': 'GZ0369',
   'deviceId': self.deviceId,
   'lang': 'zh_cn',
   'Cache-Control': 'no-cache',
   'Content-Type': 'application/x-www-form-urlencoded',
   'Version': '2604028',
   'PackageName': 'com.ae06aebdbb.y286327f5a.ofe849883320260517',
   'Ver': '3.0.3.2',
   'api-ver': '3.0.3.2',
   'Referer': self.host,
  }

 # ---------- 加解密 ----------
 def aes_encrypt(self, text, key, iv):
  try:
   cipher = AES.new(key.encode('utf-8'), AES.MODE_CBC, iv.encode('utf-8'))
   return cipher.encrypt(pad(text.encode('utf-8'), AES.block_size)).hex().upper()
  except Exception as e:
   print(f"[瓜子] AES 加密失败: {e}")
   return ''

 def aes_decrypt(self, hex_text, key, iv):
  try:
   cipher = AES.new(key.encode('utf-8'), AES.MODE_CBC, iv.encode('utf-8'))
   raw = unpad(cipher.decrypt(bytes.fromhex(hex_text)), AES.block_size)
   return raw.decode('utf-8', errors='ignore')
  except Exception as e:
   print(f"[瓜子] AES 解密失败: {e}")
   return ''

 def rsa_encrypt(self, text):
  try:
   key = RSA.import_key(base64.b64decode(self.RSA_PUBLIC_KEY))
   return base64.b64encode(PKCS1_v1_5.new(key).encrypt(text.encode('utf-8'))).decode('utf-8')
  except Exception as e:
   print(f"[瓜子] RSA 加密失败: {e}")
   return ''

 def rsa_decrypt(self, encrypted_b64):
  """服务端 data.keys 用内置私钥解密，返回 {iv, key} 明文 JSON 字符串"""
  try:
   key = RSA.import_key(self.RSA_PRIVATE_KEY)
   raw = PKCS1_v1_5.new(key).decrypt(base64.b64decode(encrypted_b64), None)
   if not raw:
    return ''
   return raw.decode('utf-8', errors='ignore')
  except Exception as e:
   print(f"[瓜子] RSA 解密失败: {e}")
   return ''

 def get_md5(self, text):
  return hashlib.md5(text.encode('utf-8')).hexdigest().upper()

 # ---------- 信封 ----------
 def _sign(self, token, request_key, t, keys):
  # token_id 在签名串中必须为空串（与 body 一致），否则 code 300
  sign_str = (
   f"token_id=,token={token},phone_type=1,request_key={request_key},"
   f"app_id=1,time={t},keys={keys}{self.SIGN_SALT}"
  )
  return self.get_md5(sign_str)

 def _envelope(self, path, payload, token='', timeout=20):
  """发送加密请求，返回 (ok, data_or_err)"""
  req_key = self.aes_encrypt(json.dumps(payload, separators=(',', ':')), self.AES_KEY, self.AES_IV)
  if not req_key:
   return False, 'request_key 生成失败'
  keys = self.rsa_encrypt(json.dumps({'iv': self.AES_IV, 'key': self.AES_KEY}, separators=(',', ':')))
  if not keys:
   return False, 'keys 生成失败'
  t = str(int(time.time()))
  body = {
   'token': token,
   'token_id': '',
   'phone_type': '1',
   'time': t,
   'phone_model': 'xiaomi-25031',
   'keys': keys,
   'request_key': req_key,
   'signature': self._sign(token, req_key, t, keys),
   'app_id': '1',
   'ad_version': '1',
  }
  url = f"{self.host}{path}"
  try:
   resp = self.post(url, headers=self.header, data=body, timeout=timeout)
  except Exception as e:
   return False, f'网络异常: {e}'

  status = getattr(resp, 'status_code', 0) or 0
  if int(status) != 200:
   return False, f'HTTP {status}'

  try:
   root = resp.json()
  except Exception:
   return False, '响应非 JSON（疑似网关页）'

  code = root.get('code')
  if code is not None and str(code) != '200':
   return False, f"code={code} msg={root.get('msg')}"

  data = root.get('data') or {}
  if not isinstance(data, dict):
   return False, 'data 结构异常'

  # 部分接口明文返回（如 index 系列无 keys）
  enc_key_info = data.get('keys') or ''
  enc_body = data.get('response_key') or ''
  if not enc_key_info or not enc_body:
   return True, data

  key_plain = self.rsa_decrypt(enc_key_info)
  if not key_plain:
   return False, '响应 keys 解密失败'
  try:
   info = json.loads(key_plain)
  except Exception:
   return False, '响应 keys 非 JSON'
  resp_key = info.get('key') or ''
  resp_iv = info.get('iv') or ''
  if not resp_key or not resp_iv:
   return False, '响应 keys 缺少 key/iv'

  plain = self.aes_decrypt(enc_body, resp_key, resp_iv)
  if not plain:
   return False, '响应体 AES 解密失败'
  try:
   return True, json.loads(plain)
  except Exception:
   return False, '响应体非 JSON'

 # ---------- 认证 ----------
 def _apply_auth(self, data):
  token = str((data or {}).get('token') or '')
  if not token:
   return False
  self.token = token
  uid = str((data or {}).get('app_user_id') or '')
  if uid:
   self.token_id = uid
  self._save_state()
  return True

 def _sign_up(self):
  payload = {'new_key': self.deviceKey, 'old_key': self.DEVICE_OLD_KEY, 'phone_type': 1, 'code': ''}
  ok, data = self._envelope('/App/Authentication/Device/signUp', payload, token='')
  if not ok:
   print(f"[瓜子] signUp 失败: {data}")
   return False
  if not self._apply_auth(data):
   print(f"[瓜子] signUp 未返回 token: {str(data)[:200]}")
   return False
  self.registered = True
  self._save_state()
  return True

 def _sign_in(self):
  payload = {'new_key': self.deviceKey, 'old_key': self.DEVICE_OLD_KEY}
  ok, data = self._envelope('/App/Authentication/Device/signIn', payload, token='')
  if not ok:
   print(f"[瓜子] signIn 失败: {data}")
   return False
  return self._apply_auth(data)

 def ensure_token(self):
  """signUp/signIn 返回的 token 可直接用于业务接口，无需再 refresh"""
  if self.token and self.token_id:
   return True
  if not self.token:
   if self.registered:
    if not self._sign_in() and not self._sign_up():
     return False
   elif not self._sign_up():
    return False
  self.header = self._build_header()
  return bool(self.token)

 def _invalidate_token(self):
  self.token = ''
  self.token_id = ''
  self._save_state()

 # ---------- 业务请求（带域名轮询与一次重认证） ----------
 def api_request(self, path, payload, need_token=True, use_cache=False, cache_key=None):
  if use_cache and cache_key in self.cache:
   cached, ts = self.cache[cache_key]
   if time.time() - ts < self.cache_timeout:
    return cached

  if need_token and not self.ensure_token():
   return None

  tried_hosts = 0
  total_hosts = len(self.HOSTS)
  while tried_hosts < total_hosts:
   token = self.token if need_token else ''
   ok, data = self._envelope(path, payload, token=token)
   if ok:
    if use_cache and cache_key:
     self.cache[cache_key] = (data, time.time())
    return data

   msg = str(data)
   # 业务级终态错误：换域名/换 token 都不会变，直接放弃，避免白跑 14 个域名
   if '资源ID' in msg or '不存在' in msg:
    print(f"[瓜子] {path} 终态错误({msg[:80]})，停止重试")
    return None

   # token 失效类错误：清空后重认证一次
   if need_token and ('301' in msg or 'token' in msg.lower() or '签名' in msg):
    self._invalidate_token()
    if self.ensure_token():
     ok2, data2 = self._envelope(path, payload, token=self.token)
     if ok2:
      return data2
     msg = str(data2)

   # 免 token 接口报 token 错误说明该接口其实需要 token，换域名无意义
   self.host_index = (self.host_index + 1) % total_hosts
   self.host = self.HOSTS[self.host_index]
   self.header = self._build_header()
   tried_hosts += 1
   print(f"[瓜子] {path} 失败({msg[:80]})，切换域名 {self.host}")

  return None

 # ---------- 工具 ----------
 @staticmethod
 def _quality_value(quality):
  if not quality:
   return 0
  q = str(quality).upper()
  if '4K' in q or '2160' in q:
   return 2160
  if '1080' in q:
   return 1080
  if '720' in q:
   return 720
  if '480' in q:
   return 480
  if '360' in q:
   return 360
  digits = ''.join(ch for ch in q if ch.isdigit())
  return int(digits) if digits else 0

 @staticmethod
 def _extend_dict(extend):
  """extend 由底层反序列化为 dict；兼容偶尔传入字符串的情况"""
  if not extend:
   return {}
  if isinstance(extend, dict):
   return extend
  try:
   parsed = json.loads(str(extend))
   return parsed if isinstance(parsed, dict) else {}
  except Exception:
   return {}

 @staticmethod
 def _year_of(raw):
  s = str(raw or '').strip()
  # 服务端对无年份数据返回 1970-01-01 占位，直接丢弃
  if s.startswith('1970'):
   return ''
  return s[:4] if len(s) >= 4 and s[:4].isdigit() else s

 def _remark(self, item):
  """优先用服务端现成文案 new_continue，避免把综艺播出日期拼成集数"""
  nc = str(item.get('new_continue') or '').strip()
  if nc:
   return nc
  continu = str(item.get('vod_continu') or '0').strip()
  total = str(item.get('d_total') or '0').strip()
  if continu and continu != '0':
   if total and total != '0' and continu == total:
    return f'全{total}集'
   return f'更新至{continu}集'
  return ''

 def _parse_vod_list(self, data):
  videos = []
  if not isinstance(data, dict):
   return videos
  for item in (data.get('list') or []):
   if not isinstance(item, dict):
    continue
   vid = str(item.get('vod_id') or '').strip()
   name = str(item.get('vod_name') or '').strip()
   if not vid or not name:
    continue
   videos.append({
    'vod_id': vid,
    'vod_name': name,
    'vod_pic': str(item.get('vod_pic') or ''),
    'vod_remarks': self._remark(item),
   })
  return videos

 # ---------- 分类 ----------
 def homeContent(self, filter):
  classes = [
   {'type_name': '电影', 'type_id': '1'},
   {'type_name': '电视剧', 'type_id': '2'},
   {'type_name': '综艺', 'type_id': '3'},
   {'type_name': '动漫', 'type_id': '4'},
   {'type_name': '海外剧', 'type_id': '5'},
   {'type_name': '短剧', 'type_id': '64'},
  ]
  areas = ['大陆', '香港', '台湾', '美国', '韩国', '日本', '英国', '法国',
   '泰国', '印度', '德国', '意大利', '西班牙', '其他']
  years = ['2026', '2025', '2024', '2023', '2022', '2021', '2020', '2019',
   '2018', '2017', '2016', '2015', '2014', '2013', '2012', '2011',
   '2010', '2009', '2008', '2007', '2006', '2005']
  sorts = [{'n': '最新', 'v': 'd_id'}, {'n': '最热', 'v': 'd_hits'}, {'n': '推荐', 'v': 'd_score'}]

  filters = {}
  for cate in classes:
   tid = cate['type_id']
   area_values = [{'n': '全部', 'v': '0'}] + [{'n': a, 'v': a} for a in areas]
   year_values = [{'n': '全部', 'v': '0'}] + [{'n': y, 'v': y} for y in years]
   year_values.append({'n': '更早', 'v': '2004'})
   filters[tid] = [
    {'key': 'area', 'name': '地区', 'value': area_values},
    {'key': 'year', 'name': '年份', 'value': year_values},
    {'key': 'sort', 'name': '排序', 'value': sorts},
   ]
  return {'class': classes, 'filters': filters}

 def homeVideoContent(self):
  """首页推荐：/App/IndexList/index 免 token，字段为 c_name / c_pic"""
  videos = []
  seen = set()
  try:
   data = self.api_request('/App/IndexList/index', {'pid': '1'}, need_token=False)
   groups = (data or {}).get('list') or []
   for grp in groups:
    if not isinstance(grp, dict):
     continue
    for it in (grp.get('list') or []):
     if not isinstance(it, dict):
      continue
     vid = str(it.get('vod_id') or '').strip()
     name = str(it.get('c_name') or it.get('vod_name') or '').strip()
     if not vid or not name or vid in seen:
      continue
     seen.add(vid)
     pic = str(it.get('c_pic') or it.get('vod_pic') or '')
     remark = str(it.get('new_continue') or it.get('cf_name') or '').strip()
     videos.append({
      'vod_id': vid,
      'vod_name': name,
      'vod_pic': pic,
      'vod_remarks': remark,
     })
  except Exception as e:
   print(f"[瓜子] 首页推荐失败: {e}")
  return {'list': videos}

 def categoryContent(self, tid, pg, filter, extend):
  videos = []
  total = 0
  page = 1
  try:
   ext = self._extend_dict(extend)
   try:
    page = int(pg)
   except Exception:
    page = 1
   if page < 1:
    page = 1
   payload = {
    'tid': str(tid),
    'page': str(page),
    'pageSize': str(self.PAGE_SIZE),
    'area': str(ext.get('area') or '0'),
    'year': str(ext.get('year') or '0'),
    'sort': str(ext.get('sort') or 'd_id'),
   }
   cache_key = f"cat_{tid}_{page}_{payload['area']}_{payload['year']}_{payload['sort']}"
   data = self.api_request('/App/IndexList/indexList', payload, use_cache=True, cache_key=cache_key)
   videos = self._parse_vod_list(data)
   if isinstance(data, dict):
    t = data.get('total')
    if isinstance(t, int):
     total = t
    elif isinstance(t, str) and t.isdigit():
     total = int(t)
  except Exception as e:
   print(f"[瓜子] 分类失败: {e}")

  pagecount = 1
  if total > 0:
   pagecount = max(1, (total + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
  elif videos:
   pagecount = 9999

  return {
   'list': videos,
   'page': page,
   'pagecount': pagecount,
   'limit': self.PAGE_SIZE,
   'total': total if total > 0 else len(videos),
  }

 # ---------- 搜索 ----------
 def searchContent(self, key, quick, pg=1):
  """
        实测服务端 findMoreVod 忽略所有分页参数，固定返回单页约 72~100 条，
        因此 pagecount 固定为 1，否则 App 会无限翻页拿到重复数据。
        """
  videos = []
  try:
   payload = {'keywords': str(key), 'order_val': '1', 'page': '1'}
   data = self.api_request('/App/Index/findMoreVod', payload)
   videos = self._parse_vod_list(data)
  except Exception as e:
   print(f"[瓜子] 搜索失败: {e}")
  return {
   'list': videos,
   'page': 1,
   'pagecount': 1,
   'limit': len(videos) if videos else self.PAGE_SIZE,
   'total': len(videos),
  }

 # ---------- 详情 ----------
 def detailContent(self, ids):
  try:
   if not ids:
    return {'list': []}
   vod_id = str(ids[0]).split('/')[0].strip()
   if not vod_id:
    return {'list': []}

   if not self.ensure_token():
    print('[瓜子] 详情失败: token 不可用')
    return {'list': []}

   play_info = self.api_request('/App/IndexPlay/playInfo', {
    'token_id': self.token_id,
    'vod_id': vod_id,
    'mobile_time': str(int(time.time())),
    'token': self.token,
   })
   vod = (play_info or {}).get('vodInfo') or {}
   if not isinstance(vod, dict) or not vod:
    print(f'[瓜子] 详情失败: playInfo 无 vodInfo ({vod_id})')
    return {'list': []}

   vurl_info = self.api_request('/App/Resource/Vurl/show', {
    'vurl_cloud_id': '2',
    'vod_d_id': vod_id,
   })

   episodes = []
   for item in ((vurl_info or {}).get('list') or []):
    if not isinstance(item, dict):
     continue
    play = item.get('play') or {}
    if not isinstance(play, dict):
     continue
    # 按画质数值降序，取最高可用档的 param 原样透传
    candidates = []
    for q, det in play.items():
     if not isinstance(det, dict):
      continue
     param = str(det.get('param') or '').strip()
     if not param:
      continue
     candidates.append((self._quality_value(q), str(q), param))
    if not candidates:
     continue
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_param = candidates[0][2]
    qualities = [q for _, q, _ in candidates]
    ep_name = str(item.get('title') or '').strip() or str(len(episodes) + 1)
    episodes.append(f"{ep_name}${best_param}||{'@'.join(qualities)}")

   # 红线：vod_play_from 与 vod_play_url 分组数必须一致；无剧集则不产出线路
   if not episodes:
    print(f'[瓜子] 无可用剧集: {vod_id}')
    return {'list': []}

   video = {
    'vod_id': vod_id,
    'vod_name': str(vod.get('vod_name') or ''),
    'vod_pic': str(vod.get('vod_pic') or ''),
    'vod_year': self._year_of(vod.get('vod_year')),
    'vod_area': str(vod.get('vod_area') or ''),
    'vod_actor': str(vod.get('vod_actor') or ''),
    'vod_director': str(vod.get('vod_director') or ''),
    'vod_content': str(vod.get('vod_use_content') or '').strip(),
    'vod_play_from': '瓜子影视',
    'vod_play_url': '#'.join(episodes),
   }
   remarks = str(vod.get('new_continue') or '').strip()
   if remarks:
    video['vod_remarks'] = remarks
   score = str(vod.get('vod_scroe') or '').strip()
   if score and score not in ('0', '0.0'):
    video['vod_score'] = score
   return {'list': [video]}
  except Exception as e:
   print(f'[瓜子] 获取详情失败: {e}')
   return {'list': []}

 # ---------- 播放 ----------
 def playerContent(self, flag, id, vipFlags):
  empty = {'parse': 0, 'playUrl': '', 'url': ''}
  try:
   if not id:
    return empty
   parts = str(id).split('||')
   param_str = parts[0].strip()
   qualities = []
   if len(parts) > 1:
    qualities = [q for q in parts[1].split('@') if q]
   qualities.sort(key=self._quality_value, reverse=True)

   base = {}
   for pair in param_str.split('&'):
    if '=' not in pair:
     continue
    k, v = pair.split('=', 1)
    if k:
     base[k] = v
   if not base:
    return empty

   if not self.ensure_token():
    print('[瓜子] 播放失败: token 不可用')
    return empty

   tried = []
   for q in (qualities or ['1080']):
    payload = dict(base)
    payload['resolution'] = q
    data = self.api_request('/App/Resource/VurlDetail/showOne', payload)
    tried.append(q)
    url = str((data or {}).get('url') or '').strip() if isinstance(data, dict) else ''
    if url:
     return {
      'parse': 0,
      'playUrl': '',
      'url': url,
      'header': {'User-Agent': self.PLAY_UA},
      'danmaku': 'http://127.0.0.1:9978/proxy?do=diydanmu',
     }

   print(f'[瓜子] 播放失败: 画质 {tried} 均无直链')
   return empty
  except Exception as e:
   print(f'[瓜子] 播放解析异常: {e}')
   return empty

 # ---------- 杂项 ----------
 def isVideoFormat(self, url):
  if not url:
   return False
  try:
   path = urllib.parse.urlparse(str(url)).path.lower()
  except Exception:
   path = str(url).lower().split('?')[0]
  return any(path.endswith(ext) for ext in ('.m3u8', '.mp4', '.avi', '.mkv', '.flv', '.ts'))

 def manualVideoCheck(self):
  pass

 def localProxy(self, params):
  return None
