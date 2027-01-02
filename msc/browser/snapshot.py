"""页面快照、可交互元素 ref 与标注截图。

ref 直接暂存在页面 DOM 上（data-msc-ref），这样无状态 CLI 每次重新连接 Chrome 后
仍能定位到上一次 snapshot 返回的元素；重新 snapshot 或页面导航后旧 ref 失效。
"""

SNAPSHOT_JS = r"""
(params) => {
  const start = params.start;
  const limit = params.limit;
  document.querySelectorAll('[data-msc-ref]').forEach(el => el.removeAttribute('data-msc-ref'));
  if (!limit || limit <= 0) return [];

  const selector = [
    'a[href]', 'button', 'input:not([type="hidden"])', 'select', 'textarea', 'summary',
    '[role]', '[contenteditable="true"]', '[onclick]'
  ].join(',');

  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const visible = (el) => {
    const style = window.getComputedStyle(el);
    if (!style || style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const textOf = (el) => clean(el.innerText || el.textContent || '');
  const nameOf = (el) => {
    const aria = clean(el.getAttribute('aria-label'));
    if (aria) return aria;
    const labelledby = clean(el.getAttribute('aria-labelledby'));
    if (labelledby) {
      const t = labelledby.split(/\s+/).map(id => {
        const n = document.getElementById(id);
        return n ? textOf(n) : '';
      }).filter(Boolean).join(' ');
      if (t) return t;
    }
    if (el.labels && el.labels.length) {
      const t = Array.from(el.labels).map(l => textOf(l) || clean(l.getAttribute('aria-label'))).filter(Boolean).join(' ');
      if (t) return t;
    }
    const ph = clean(el.getAttribute('placeholder'));
    if (ph) return ph;
    const alt = clean(el.getAttribute('alt'));
    if (alt) return alt;
    const title = clean(el.getAttribute('title'));
    if (title) return title;
    const text = textOf(el);
    if (text) return text;
    if (el.tagName === 'INPUT') return clean(el.value || el.getAttribute('name') || '');
    return '';
  };
  const roleOf = (el) => {
    const explicit = clean(el.getAttribute('role')).split(' ')[0];
    if (explicit) return explicit.toLowerCase();
    const tag = el.tagName.toLowerCase();
    if (tag === 'a') return 'link';
    if (tag === 'button' || tag === 'summary') return 'button';
    if (tag === 'select') return 'combobox';
    if (tag === 'textarea') return 'textbox';
    if (tag === 'input') {
      const type = (el.getAttribute('type') || 'text').toLowerCase();
      if (['button', 'submit', 'reset', 'image', 'file'].includes(type)) return 'button';
      if (type === 'checkbox' || type === 'radio') return type;
      if (type === 'range') return 'slider';
      if (type === 'number') return 'spinbutton';
      if (type === 'search') return 'searchbox';
      return 'textbox';
    }
    if (el.isContentEditable) return 'textbox';
    return tag;
  };

  const out = [];
  let refNumber = start;
  for (const el of Array.from(document.querySelectorAll(selector))) {
    if (out.length >= limit) break;
    if (!visible(el)) continue;
    const tag = el.tagName.toLowerCase();
    if (tag === 'input' && (el.getAttribute('type') || '').toLowerCase() === 'hidden') continue;

    let role;
    try {
      role = roleOf(el);
    } catch (e) {
      role = tag;
    }
    const ref = 'e' + refNumber;
    refNumber += 1;
    el.setAttribute('data-msc-ref', ref);
    const item = {ref: ref, role: role, tag: tag};
    const name = nameOf(el);
    if (name) item.name = name.slice(0, 120);
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (type) item.type = type;

    if (tag === 'input' || tag === 'textarea' || tag === 'select') {
      if (type === 'password') {
        item.filled = !!el.value;
      } else if (tag === 'select') {
        if (el.value) item.value = clean(el.value).slice(0, 200);
        const opt = el.selectedOptions && el.selectedOptions[0];
        if (opt) item.selected_text = clean(opt.textContent).slice(0, 100);
      } else {
        const value = clean(el.value);
        if (value) item.value = value.slice(0, 300);
      }
      if (el.placeholder) item.placeholder = clean(el.placeholder).slice(0, 120);
      if (el.disabled) item.disabled = true;
      if (el.readOnly) item.readonly = true;
      if (el.required) item.required = true;
    }
    if ('checked' in el && (type === 'checkbox' || type === 'radio' || ['checkbox', 'radio', 'switch'].includes(role))) {
      item.checked = !!el.checked;
    }
    if (tag === 'a' && el.href) item.href = String(el.href).slice(0, 300);
    const expanded = el.getAttribute('aria-expanded');
    if (expanded !== null) item.expanded = expanded === 'true';
    out.push(item);
  }
  return out;
}
"""

OVERLAY_ADD_JS = r"""
() => {
  document.querySelectorAll('[data-msc-overlay]').forEach(el => el.remove());
  for (const el of Array.from(document.querySelectorAll('[data-msc-ref]'))) {
    const ref = el.getAttribute('data-msc-ref');
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    const box = document.createElement('div');
    box.setAttribute('data-msc-overlay', '1');
    box.textContent = ref;
    box.style.cssText = [
      'position:absolute', 'left:' + (r.left + window.scrollX) + 'px',
      'top:' + (r.top + window.scrollY) + 'px', 'background:#ff0055', 'color:#fff',
      'font:bold 12px/1.4 monospace', 'padding:2px 5px', 'border-radius:3px',
      'z-index:2147483647', 'pointer-events:none', 'white-space:nowrap'
    ].join(';');
    document.documentElement.appendChild(box);
  }
  return document.querySelectorAll('[data-msc-overlay]').length;
}
"""

OVERLAY_REMOVE_JS = r"""
() => {
  document.querySelectorAll('[data-msc-overlay]').forEach(el => el.remove());
  return true;
}
"""


def build_snapshot(session, max_elements: int = 150, max_text: int = 2000) -> dict:
    """采集当前页面：可交互元素、ref、可见文本、滚动信息。"""
    page = session.page
    if page is None:
        raise RuntimeError('当前没有可用的页面')
    max_elements = max(0, int(max_elements))
    max_text = max(0, int(max_text))

    try:
        frames = list(page.frames)
    except Exception:
        frames = [page.main_frame] if hasattr(page, 'main_frame') else []

    elements = []
    next_ref = 1
    for frame_index, frame in enumerate(frames):
        remaining = max_elements - len(elements)
        try:
            frame_elements = frame.evaluate(SNAPSHOT_JS, {'start': next_ref, 'limit': max(0, remaining)})
        except Exception:
            frame_elements = []
        if not isinstance(frame_elements, list):
            frame_elements = []
        for item in frame_elements:
            if isinstance(item, dict):
                item['frame'] = frame_index
                elements.append(item)
        next_ref += len(frame_elements)

    text = ''
    if max_text > 0:
        try:
            text = page.evaluate("() => document.body ? (document.body.innerText || '') : ''") or ''
            text = str(text).strip()
            if len(text) > max_text:
                text = text[:max_text] + '…'
        except Exception:
            text = ''

    try:
        ready_state = page.evaluate('() => document.readyState')
    except Exception:
        ready_state = None

    try:
        scroll = page.evaluate("""() => ({
            x: window.scrollX,
            y: window.scrollY,
            width: document.documentElement ? document.documentElement.scrollWidth : 0,
            height: document.documentElement ? document.documentElement.scrollHeight : 0,
            viewport_width: window.innerWidth,
            viewport_height: window.innerHeight
        })""")
    except Exception:
        scroll = None

    session.snapshot_version += 1
    title = ''
    try:
        title = page.title()
    except Exception:
        pass
    return {
        'ok': True,
        'action': 'snapshot',
        'tab': session.page_index(),
        'url': page.url,
        'title': title,
        'snapshot_version': session.snapshot_version,
        'ready_state': ready_state,
        'frames': len(frames),
        'element_count': len(elements),
        'scroll': scroll,
        'elements': elements,
        'text': text,
    }


def add_overlays(page) -> int:
    total = 0
    try:
        frames = list(page.frames)
    except Exception:
        frames = []
    for frame in frames:
        try:
            count = frame.evaluate(OVERLAY_ADD_JS)
            if isinstance(count, int):
                total += count
        except Exception:
            continue
    return total


def remove_overlays(page):
    try:
        frames = list(page.frames)
    except Exception:
        frames = []
    for frame in frames:
        try:
            frame.evaluate(OVERLAY_REMOVE_JS)
        except Exception:
            continue
