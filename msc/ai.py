"""OpenAI 兼容大模型接口与 JSON 结果提取"""
import json
import time

from msc.config import load_config
from msc.m_logger import logger


class AINetworkError(Exception):
    """模型接口网络/超时异常"""


class AIResponseError(Exception):
    """模型返回内容无法解析为 JSON"""


def extract_json(text: str, as_list: bool = False):
    """从模型返回文本中提取 JSON

    优先直接解析；失败时跳过 Markdown 代码块、说明文字，从 { 或 [ 起用 JSONDecoder 解析。
    """
    text = str(text or '').strip()
    if not text:
        raise AIResponseError('模型返回为空')

    def normalize(value):
        if as_list:
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                return [value]
            raise AIResponseError(f'模型返回不是 JSON 数组/对象: {type(value).__name__}')
        if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict):
            return value[0]
        if not isinstance(value, (dict, list)):
            raise AIResponseError(f'模型返回不是 JSON 对象/数组: {type(value).__name__}')
        return value

    try:
        return normalize(json.loads(text))
    except (json.JSONDecodeError, AIResponseError):
        pass

    decoder = json.JSONDecoder()
    candidates = [i for i, ch in enumerate(text) if ch in '{[']
    for start in candidates:
        try:
            value, _ = decoder.raw_decode(text[start:])
            return normalize(value)
        except (json.JSONDecodeError, AIResponseError):
            continue
    raise AIResponseError(f'无法从模型返回中提取 JSON: {text[:300]}')


class AIClient:
    """OpenAI 兼容 Chat Completions 客户端（openai 依赖延迟加载）"""

    def __init__(self, model: str, base_url: str | None = None, api_key: str | None = None,
                 timeout: int = 60, enable_thinking: bool = False,
                 extra_body: dict | None = None, max_retries: int = 3, retry_delay: float = 1.0):
        self.model = model
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout
        self.enable_thinking = enable_thinking
        self.extra_body = dict(extra_body or {})
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._client = None

    @classmethod
    def from_config(cls, section: str = 'tokenhub', config: dict | None = None) -> 'AIClient':
        cfg = config if config is not None else load_config()
        section_cfg = cfg.get(section) or {}
        return cls(
            model=section_cfg['model'],
            base_url=section_cfg.get('url'),
            api_key=section_cfg.get('api_key'),
            timeout=int(section_cfg.get('timeout', 60)),
            enable_thinking=bool(section_cfg.get('enable_thinking', False)),
        )

    def _ensure_client(self):
        if self._client is not None:
            return
        try:
            from openai import OpenAI
        except ImportError as e:
            raise ImportError('使用 msc.ai 需要安装 openai，请执行：pip install "msc-rpa[ai]"') from e
        self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def _create_completion(self, content: str, thinking: bool | None = None):
        self._ensure_client()
        from openai import APIConnectionError, APITimeoutError

        enable = self.enable_thinking if thinking is None else thinking
        extra_body = dict(self.extra_body)
        extra_body.setdefault('enable_thinking', enable)
        extra_body.setdefault('chat_template_kwargs', {'enable_thinking': enable})
        logger.info(f'AI请求 model={self.model} base_url={self.base_url}')
        try:
            return self._client.chat.completions.create(
                model=self.model,
                messages=[{'role': 'user', 'content': content}],
                extra_body=extra_body,
                timeout=self.timeout,
            )
        except APITimeoutError as e:
            raise AINetworkError('大语言模型响应超时') from e
        except APIConnectionError as e:
            raise AINetworkError(f'大语言模型连接失败: {e}') from e

    def chat(self, content: str, thinking: bool | None = None) -> str:
        """发送单轮对话请求，返回模型文本内容"""
        resp = self._create_completion(content, thinking=thinking)
        return resp.choices[0].message.content or ''

    def chat_json(self, content: str, as_list: bool = False, thinking: bool | None = None,
                  max_retries: int | None = None):
        """请求并解析 JSON；网络异常和无法解析结果按配置重试"""
        retries = self.max_retries if max_retries is None else max_retries
        last_error = None
        for attempt in range(1, retries + 1):
            try:
                text = self.chat(content, thinking=thinking)
                logger.info(f'AI返回内容:\n{text}')
                return extract_json(text, as_list=as_list)
            except (AINetworkError, AIResponseError) as e:
                last_error = e
                if attempt >= retries:
                    raise
                delay = self.retry_delay * attempt
                logger.warning(f'AI请求/解析失败（{attempt}/{retries}），{delay}s 后重试: {e}')
                time.sleep(delay)
        raise last_error


def get_ai_result(content: str, thingking: bool = False, client: AIClient | None = None):
    """兼容旧调用：返回 OpenAI 原始响应对象"""
    client = client or AIClient.from_config()
    return client._create_completion(content, thinking=thingking)


def get_ai_result_for_json(content: str, lst: bool = False, thingking: bool = False,
                           client: AIClient | None = None):
    """兼容旧调用：请求并返回解析后的 JSON"""
    client = client or AIClient.from_config()
    return client.chat_json(content, as_list=lst, thinking=thingking)