import pandas as pd


def pd_read_excel(filepath, sheet_name: str | int = 0, **kwargs):
    """pandas读取excel（全部处理为文本类型并去除多余空格）"""
    df: pd.DataFrame = pd.read_excel(filepath, sheet_name=sheet_name, keep_default_na=False, dtype=str, **kwargs)
    for clm in df.columns:
        df[clm] = df[clm].str.strip()
    return df


def pd_read_csv(filepath: str, **kwargs):
    """pandas读取csv（全部处理为文本类型并去除多余空格）"""
    df: pd.DataFrame = None
    for encod in ['utf-8-sig', 'gbk', 'gb18030', 'utf-8']:
        try:
            df = pd.read_csv(filepath, keep_default_na=False, dtype=str, encoding=encod, **kwargs)
            break
        except UnicodeDecodeError:
            continue
    if df is None:
        raise ValueError(f'无法识别文件编码（已尝试 utf-8-sig/gbk/gb18030/utf-8）: {filepath}')
    for clm in df.columns:
        df[clm] = df[clm].str.strip()
    return df


def pd_read_list(lst, head: int | None = 0, **kwargs) -> pd.DataFrame:
    """pandas读取list直接转为DataFrame，默认将首行设为表头"""
    df = pd.DataFrame(lst, **kwargs)
    df.fillna('', inplace=True)
    for clm in df.columns:
        df[clm] = df[clm].str.strip()
    if isinstance(head, int):
        df.columns = df.iloc[head]
        df = df.iloc[head + 1:].reset_index(drop=True)
    return df
