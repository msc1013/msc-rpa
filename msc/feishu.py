"""飞书自建应用机器人通知

- 卡片构建基础：build_fs_card / field / value_text
- 应用凭证、tenant_access_token 缓存、上传图片、发送文本/卡片
- FeishuNotifier：绑定一个群 chat_id 的发送器
- 关键词兜底：默认要求消息内容包含 "RPA"，可通过 keyword 参数修改或置空
"""
import json
import mimetypes
import time
from pathlib import Path

import requests

from msc.config import load_config
from msc.base import datetime_now
from msc.logger import logger

RPA_KEYWORD = 'RPA'
FEISHU_MAX_RETRIES = 3
FEISHU_RETRY_DELAY = 1
FEISHU_API_BASE = 'https://open.feishu.cn/open-apis'
_TENANT_TOKEN_CACHE: dict[tuple[str, str], tuple[str, float]] = {}


def value_text(value, default='/'):
    """卡片值文本处理：None/空串显示为 default"""
    if value is None:
        return default
    text = str(value).strip()
    return text or default


def short_value(value, default='/'):
    """单行卡片值：压缩连续空白与换行"""
    return ' '.join(value_text(value, default).split())


def field(label, value, short=True):
    """构建飞书卡片字段"""
    text = short_value(value) if short else value_text(value)
    return {
        'is_short': short,
        'text': {'tag': 'lark_md', 'content': f'**{label}：**{text}'},
    }


def md(content):
    """构建飞书卡片 markdown 区块"""
    return {'tag': 'div', 'text': {'tag': 'lark_md', 'content': str(content)}}


def build_fs_card(title, template='blue', summary=None, fields=None, sections=None, note=None):
    """构建飞书交互卡片 payload"""
    elements = []
    if summary:
        elements.append(md(summary))
    if fields:
        for i in range(0, len(fields), 6):
            elements.append({'tag': 'div', 'fields': fields[i:i + 6]})
    for section in sections or []:
        elements.append(md(section) if isinstance(section, str) else section)
    if note:
        elements.append({'tag': 'note', 'elements': [{'tag': 'plain_text', 'content': str(note)}]})
    return {
        'msg_type': 'interactive',
        'card': {
            'config': {'wide_screen_mode': True},
            'header': {
                'template': template,
                'title': {'tag': 'plain_text', 'content': title},
            },
            'elements': elements or [md(' ')],
        },
    }


def _card_log_text(payload: dict) -> str:
    card = payload.get('card', {})
    lines = [card.get('header', {}).get('title', {}).get('content', '')]
    for element in card.get('elements', []):
        tag = element.get('tag')
        if tag == 'div':
            if 'text' in element:
                lines.append(element['text'].get('content', ''))
            for item in element.get('fields', []):
                lines.append(item.get('text', {}).get('content', ''))
        elif tag == 'note':
            for item in element.get('elements', []):
                lines.append(item.get('content', ''))
    return '\n'.join(x for x in lines if x)


def _ensure_keyword_text(text, keyword: str | None) -> str:
    text = str(text)
    if not keyword or keyword in text:
        return text
    return f'[{keyword}] {text}'


def _ensure_keyword_payload(payload: dict, keyword: str | None) -> dict:
    """兜底保证通知内容包含配置的关键词（默认 RPA）"""
    if not keyword:
        return payload
    if payload.get('msg_type') == 'text':
        content = payload.setdefault('content', {})
        content['text'] = _ensure_keyword_text(content.get('text', ''), keyword)
    elif payload.get('msg_type') == 'interactive':
        if keyword not in _card_log_text(payload):
            header = payload.setdefault('card', {}).setdefault('header', {})
            title = header.setdefault('title', {'tag': 'plain_text', 'content': ''})
            title['content'] = _ensure_keyword_text(title.get('content', ''), keyword)
    return payload


def _resolve_credentials(app_id: str | None = None, app_secret: str | None = None):
    if app_id and app_secret:
        return app_id, app_secret
    cfg = load_config(default={}).get('feishu', {})
    app_id = str(app_id or cfg.get('app_id') or '').strip()
    app_secret = str(app_secret or cfg.get('app_secret') or '').strip()
    return app_id, app_secret


def clear_token_cache():
    """清空 tenant_access_token 缓存（测试或切换应用时可调用）"""
    _TENANT_TOKEN_CACHE.clear()


def get_tenant_access_token(app_id: str | None = None, app_secret: str | None = None,
                            force: bool = False) -> str:
    """获取并缓存飞书自建应用 tenant_access_token"""
    app_id, app_secret = _resolve_credentials(app_id, app_secret)
    if not app_id or not app_secret:
        raise RuntimeError('未配置 feishu.app_id / feishu.app_secret')
    now = time.time()
    cache_key = (app_id, app_secret)
    cached = _TENANT_TOKEN_CACHE.get(cache_key)
    if not force and cached and cached[1] > now + 60:
        return cached[0]
    resp = requests.post(
        f'{FEISHU_API_BASE}/auth/v3/tenant_access_token/internal',
        json={'app_id': app_id, 'app_secret': app_secret},
        timeout=30,
    )
    result = resp.json()
    if result.get('code') != 0 or not result.get('tenant_access_token'):
        raise RuntimeError(f'获取 tenant_access_token 失败: {result}')
    token = result['tenant_access_token']
    expire = int(result.get('expire', 7200))
    _TENANT_TOKEN_CACHE[cache_key] = (token, now + expire)
    return token


def upload_image(image_path, app_id: str | None = None, app_secret: str | None = None) -> str:
    """上传图片到飞书，返回 image_key（用于图片消息/卡片图片）"""
    path = Path(image_path)
    if not path.is_file() or path.stat().st_size <= 0:
        raise FileNotFoundError(f'图片不存在或为空: {path}')
    token = get_tenant_access_token(app_id, app_secret)
    mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
    with path.open('rb') as f:
        resp = requests.post(
            f'{FEISHU_API_BASE}/im/v1/images',
            headers={'Authorization': f'Bearer {token}'},
            data={'image_type': 'message'},
            files={'image': (path.name, f, mime)},
            timeout=60,
        )
    result = resp.json()
    image_key = (result.get('data') or {}).get('image_key')
    if result.get('code') != 0 or not image_key:
        raise RuntimeError(f'上传飞书图片失败: {result}')
    return image_key


def send_app_message(chat_id: str, msg_type: str, content,
                     app_id: str | None = None, app_secret: str | None = None,
                     keyword: str | None = RPA_KEYWORD):
    """以应用机器人身份向指定群发送消息，网络异常自动重试"""
    if not chat_id:
        raise ValueError('chat_id 为空')
    if msg_type == 'interactive':
        card = content if isinstance(content, dict) else json.loads(content)
        payload = _ensure_keyword_payload({'msg_type': 'interactive', 'card': card}, keyword)
        content_str = json.dumps(payload['card'], ensure_ascii=False)
        log_text = _card_log_text(payload)
    elif msg_type == 'text':
        text_content = content if isinstance(content, dict) else {'text': str(content)}
        payload = _ensure_keyword_payload({'msg_type': 'text', 'content': text_content}, keyword)
        content_str = json.dumps(payload['content'], ensure_ascii=False)
        log_text = payload['content'].get('text', '')
    else:
        content_str = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
        log_text = content_str[:500]
    body = {'receive_id': chat_id, 'msg_type': msg_type, 'content': content_str}
    logger.info(f'发送飞书通知 chat_id={chat_id}\n{log_text}')
    for attempt in range(1, FEISHU_MAX_RETRIES + 1):
        try:
            token = get_tenant_access_token(app_id, app_secret)
            resp = requests.post(
                f'{FEISHU_API_BASE}/im/v1/messages',
                params={'receive_id_type': 'chat_id'},
                headers={'Authorization': f'Bearer {token}',
                         'Content-Type': 'application/json; charset=utf-8'},
                json=body,
                timeout=60,
            )
            result = resp.json()
            if result.get('code') != 0:
                raise RuntimeError(f'应用机器人发送消息失败: {result}')
            return result
        except (requests.RequestException, ValueError) as e:
            if attempt >= FEISHU_MAX_RETRIES:
                logger.error(f'飞书通知发送失败（{attempt}/{FEISHU_MAX_RETRIES}）: {e}')
                raise
            delay = FEISHU_RETRY_DELAY * attempt
            logger.warning(f'飞书通知发送失败（{attempt}/{FEISHU_MAX_RETRIES}），{delay}s 后重试: {e}')
            time.sleep(delay)


def send_app_card(chat_id: str, card: dict, app_id: str | None = None,
                  app_secret: str | None = None, keyword: str | None = RPA_KEYWORD):
    """以应用机器人身份向指定群发送交互卡片"""
    return send_app_message(chat_id, 'interactive', card, app_id=app_id,
                            app_secret=app_secret, keyword=keyword)


def create_flow_notifier(flow_key: str, flow_name: str, short_name: str | None = None,
                         config: dict | None = None, keyword: str | None = RPA_KEYWORD):
    """按流程 key 读取配置中的群 chat_id 并创建发送器"""
    cfg = config if config is not None else load_config(default={})
    chat_id = str(((cfg.get('feishu') or {}).get('chat_ids') or {}).get(flow_key) or '').strip()
    if not chat_id:
        raise RuntimeError(f'未配置 feishu.chat_ids.{flow_key}')
    return FeishuNotifier(flow_name, short_name, chat_id=chat_id, keyword=keyword)


class FeishuNotifier:
    """绑定某个群 chat_id 的飞书应用机器人发送器"""

    def __init__(self, flow_name: str = '', short_name: str | None = None,
                 chat_id: str | None = None, app_id: str | None = None,
                 app_secret: str | None = None, keyword: str | None = RPA_KEYWORD):
        self.flow_name = flow_name
        self.short_name = short_name or flow_name
        self.chat_id = str(chat_id or '').strip()
        self.app_id = app_id
        self.app_secret = app_secret
        self.keyword = keyword

    def send_card(self, title, template='blue', summary=None, fields=None, sections=None, note=None):
        payload = build_fs_card(
            title, template, summary=summary, fields=fields, sections=sections, note=note)
        payload = _ensure_keyword_payload(payload, self.keyword)
        return send_app_card(
            self.chat_id, payload['card'], app_id=self.app_id,
            app_secret=self.app_secret, keyword=self.keyword,
        )

    def send_text(self, text):
        text = _ensure_keyword_text(text, self.keyword)
        return send_app_message(
            self.chat_id, 'text', {'text': text}, app_id=self.app_id,
            app_secret=self.app_secret, keyword=self.keyword,
        )

    def send_error(self, message, login: bool = False, mention_all: bool = False,
                   image_key: str | None = None, chat_id: str | None = None,
                   use_app: bool = True, raise_on_error: bool = False,
                   image_alt: str = '登录失败页面截图'):
        """发送通用异常/登录失败卡片

        :param message: 错误信息
        :param login: 是否为登录失败卡片
        :param mention_all: 是否在摘要中 @所有人
        :param image_key: 可选的飞书图片 image_key，会内嵌到卡片中
        :param chat_id: 覆盖发送群 chat_id
        :param use_app: 保留参数，兼容旧调用
        :param raise_on_error: 发送失败时是否继续抛出异常，默认仅记录日志
        :param image_alt: 内嵌图片的替代文本
        """
        short_name = self.short_name
        prefix = f'{self.keyword} ' if self.keyword else ''
        if login:
            title = f'❌ {prefix}无法执行 · {short_name}'
            summary = '**登录态失效或系统访问失败，流程已停止。**'
            if mention_all:
                summary = '<at user_id="all">所有人</at>\n' + summary
            error_type = '登录失败'
        else:
            title = f'❌ {prefix}执行异常 · {short_name}'
            summary = '**流程执行异常，已停止。**'
            if mention_all:
                summary = '<at user_id="all">所有人</at>\n' + summary
            error_type = '执行异常'
        fields = [
            field('流程', short_name),
            field('时间', datetime_now()),
            field('类型', error_type),
            field('错误信息', message, short=False),
        ]
        payload = build_fs_card(title, 'red', summary=summary, fields=fields,
                                note='详情请查看日志。')
        if image_key:
            payload['card']['elements'].append({
                'tag': 'img',
                'img_key': image_key,
                'alt': {'tag': 'plain_text', 'content': image_alt},
            })
        target_chat_id = str(chat_id or self.chat_id or '').strip()
        try:
            payload = _ensure_keyword_payload(payload, self.keyword)
            return send_app_card(
                target_chat_id, payload['card'], app_id=self.app_id,
                app_secret=self.app_secret, keyword=self.keyword,
            )
        except Exception as e:
            logger.error(f'发送异常通知失败: {e}')
            if raise_on_error:
                raise
            return {'code': -1, 'msg': str(e)}