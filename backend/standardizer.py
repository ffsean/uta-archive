"""Port of cell04_standardizer_v8_3_5.py; pure-Python, filesystem-safe backend."""

import re, json, unicodedata

from collections import defaultdict, Counter

from difflib import SequenceMatcher

from functools import lru_cache

from pathlib import Path



SPECIAL_PREFIXES = (
    '✨', '🎵', '🎧', '🎤', '🎶', '🍄', '🧪', '🥒', '☯️',
    '*', '~', '`', '"', "'", '#', '＃',
    '【', '】', '[', ']', '｢', '｣', '「', '」', '〈', '〉', '《', '》', '［', '］',
    '・', '、', '。', '．', '，',
    '！', '？', '：', '；', '＄', '％', '＆', '＊', '＋', '＝', '＜', '＞', '＠', '＾', '＿', '｀',
    '｛', '｜', '｝', '～', '♪', '♫', '♬',
    '❤', '♥', '💙', '💚', '💛', '💜', '📷', '📸', '🦊', '🚹', '🚺',
    '⭐', '🌟', '💫', '⚡', '🔥', '💧', '🌙', '🌸', '🎹', '💎',
    '✅', '❌', '⚠️', '❗', '❓', '📚', '💪',
    '→', '←', '↑', '↓', '⇒', '⇐', '＼', '〜', '🎸',
    '_♫', '♫_', '♫',
    '≪≪≪', '≫≫≫',
    '- 1曲目:', '- 1st:', '- 2曲目:', '- 2nd:', '- 3曲目:', '- 3rd:',
    '〜', '~', '～',
    '🎤',
)

END_DECORATIONS = (
    '🎸', '🎤', '🎵', '🎶', '✨', '⭐', '🌟', '💫', '⚡', '🔥', '💧',
    '♥', '❤', '💜', '💙', '💚', '💛', '💕', '🤍',
    '♫', '♬', '♪',
    '≫≫≫',
)

SPECIAL_TITLE_PATTERNS = [
    r"^エルの絵本\s*[【［『「].*[】］』」]$",
    r"^エルの絵本\s*\(.*\)$",
]

SPECIAL_SKIP_PATTERNS = [
    r"^\-.*$",
    r'^".*"$',
    r"^.*VTuber.*$",
]

ARTIST_STOP_CHARS = (
    "🍎", "⭐", "✨", "🎤", "🎸", "🦊", "💀", "😭", "👶", "🚹", "🚺", "📷",
)

IGNORE_ARTIST_PAREN = (
    "アカペラ", "サビ", "ミュート", "キー", "事故", "グダグダ", "カミカミ",
    "ver", "処理", "一番のみ", "途中", "ミリしら", "ショート", "ロング",
    "途中まで", "一部", "カット", "編集", "試し", "練習", "リハ", "本番",
    "おまけ", "番外", "オマケ", "初披露", "音源", "カラオケ", "オフボーカル",
    "作曲", "作詞", "編曲",
    "歌ってみた", "カヴァー", "カバー", "Cover",
    "初見", "聞いてみた", "聴いてみた",
)

NON_SONG_JAPANESE = (
    "配信スタート", "トーク", "雑談", "告知", "挨拶", "休憩", "アンコール",
    "待機", "リクエスト", "マシュマロ", "チャンネル", "登録", "購読", "高評価",
    "教祖登壇", "選手権", "ぶいかふぇ", "コメント", "スパチャ", "メンギフ",
    "コラボカフェ", "セットリスト", "宣伝たーいむ"
)

NON_SONG_ENGLISH_PATTERN = re.compile(
    r'\bstart\b|\bopening\b|\bop\b|\bend\b|\bending\b|\bed\b'
    r'|\bmc\b|\bwww\b|\bww\b|\bset\s+list\b',
    re.IGNORECASE
)

RE_TIMESTAMP_LINE = re.compile(r'^(\d{1,2}:)?\d{2}:\d{2}\s*$')

RE_TIMESTAMP_PREFIX = re.compile(r'^(\d{1,2}:)?\d{2}:\d{2}\s*')

RE_TIMESTAMP_PREFIX_WITH_TILDE = re.compile(r'^[〜~～]\s*(\d{1,2}:)?\d{2}:\d{2}\s*')

RE_BRACKET_PREFIX = re.compile(r'^\[\d+\]\s*')

RE_NUMBER_PREFIX = re.compile(r'^\(\d+\)\s*|^（\d+）\s*')

RE_DASH_NUMBER_PREFIX = re.compile(r'^[─－]\s*\d+[\.\．]?\s*')

RE_DOT_PREFIX = re.compile(r'^\d+[\.\．]\s*')

RE_HYPHEN_PREFIX = re.compile(r'^\d+\-\s*')

RE_BRACKET_CONTENT = re.compile(r'[《『［【]([^》』］】]*)[》』］】]')

RE_BRACKET_REMOVE = re.compile(r'[《『［【][^》』］】]*[》』］】]')

RE_PAREN_CONTENT = re.compile(r'(.*?)[\(\（](.*?)[\)\）]')

RE_EMOJI = re.compile(
    r'[\U0001F300-\U0001FAFF'
    r'\u2600-\u27BF'
    r'\uFE0F'
    r'\u200D]+'
)

RE_HAS_VALID_CHAR = re.compile(
    r'[A-Za-z0-9\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]'
)

RE_SYMBOL_ONLY = re.compile(
    r'^[\s\-/()（）【】\[\]『』「」《》〈〉'
    r'｛｝＜＞＋＝！？：；、。．，…〜~～'
    r'!,.?:;_]+$'
)

RE_EMOJI_ONLY = re.compile(
    r'^[\U0001F300-\U0001FAFF'
    r'\u2600-\u27BF'
    r'\uFE0F'
    r'\u200D\s]+$'
)

RE_SPECIAL_PREFIX = re.compile(
    r'^[✨🎵🎧🎤🎶🍄🧪🥒☯️'
    r'\*~`"\'#＃'
    r'【】\[\]｢｣「」〈〉《》［］'
    r'・、。．，！？：；＄％＆＊＋＝＜＞＠＾＿｀｛｜｝～'
    r'♪♫♬❤♥💙💚💛💜📷🦊🚹🚺📸'
    r'⭐🌟💫⚡🔥💧🌙🌸🎹💎'
    r'✅❌⚠️❗❓📚💪'
    r'→←↑↓⇒⇐＼〜🎸]+'
)

RE_SPACE = re.compile(r'\s+')

RE_MULTI_SLASH = re.compile(r'\s*/\s*')

RE_YEAR_SUFFIX = re.compile(r'\s*[\(（]\d{4}[\)）]\s*$')

RE_YEAR_JP = re.compile(r'\s*[（(]\s*(?:19|20)\d{2}\s*[）)]\s*$')

RE_JAPANESE_ERA_YEAR = re.compile(r'\s*(?:昭和|平成|令和|大正|明治)\s*\d+\s*年?\s*$')

def has_non_song_keyword(text):
    if not isinstance(text, str):
        return False
    if len(text.strip()) < 2:
        return False
    for kw in NON_SONG_JAPANESE:
        if kw in text:
            return True
    return bool(NON_SONG_ENGLISH_PATTERN.search(text))

def contains_valid_char(text):
    if not text:
        return False
    return bool(RE_HAS_VALID_CHAR.search(text))

def is_symbol_only(text):
    if not text:
        return True
    return bool(RE_SYMBOL_ONLY.fullmatch(text.strip()))

def is_emoji_only(text):
    if not text:
        return True
    return bool(RE_EMOJI_ONLY.fullmatch(text.strip()))

def strip_special_prefix(text):
    if not text:
        return ""

    result = text.strip()
    changed = True

    while changed and result:
        changed = False

        special_prefixes = [
            '_♫', '♫_',
            '≪≪≪',
            '- 1曲目:', '- 1st:', '- 2曲目:', '- 2nd:', '- 3曲目:', '- 3rd:',
            '〜', '~', '～',
            '🎤',
        ]
        for prefix in special_prefixes:
            if result.startswith(prefix):
                result = result[len(prefix):].lstrip()
                changed = True
                break
        if changed:
            continue

        m = re.match(r'^(\d{1,5})(?:\.\s*|\s+)(?=[^\d])', result)
        if m:
            matched = m.group(0)
            result = result[len(matched):].lstrip()
            changed = True
            continue

        m = RE_EMOJI.match(result)
        if m:
            matched = m.group(0)
            result = result[len(matched):].lstrip()
            changed = True
            continue

        m = RE_SPECIAL_PREFIX.match(result)
        if m:
            matched = m.group(0)
            result = result[len(matched):].lstrip()
            changed = True

    return result.strip()

def strip_end_decorations(text):
    if not text:
        return ""

    result = text.strip()
    changed = True

    while changed and result:
        changed = False

        for deco in END_DECORATIONS:
            if result.endswith(deco):
                result = result[:-len(deco)].rstrip()
                changed = True
                break

    return result.strip()

def normalize_content(raw_text):
    if not isinstance(raw_text, str):
        return ""

    result = raw_text.strip()

    if not result:
        return ""

    result = RE_TIMESTAMP_PREFIX_WITH_TILDE.sub('', result)
    result = RE_TIMESTAMP_PREFIX.sub('', result)

    result = RE_BRACKET_PREFIX.sub('', result)
    result = RE_NUMBER_PREFIX.sub('', result)
    result = RE_DASH_NUMBER_PREFIX.sub('', result)
    result = RE_DOT_PREFIX.sub('', result)
    result = RE_HYPHEN_PREFIX.sub('', result)

    result = strip_special_prefix(result)

    result = RE_HYPHEN_PREFIX.sub('', result)
    result = RE_DASH_NUMBER_PREFIX.sub('', result)

    result = result.strip('「」『』【】[]()（）"\'')

    result = RE_SPACE.sub(' ', result).strip()

    return result

def normalize_to_slash(text):
    if not isinstance(text, str):
        return ""

    result = text.strip()

    if not result:
        return ""

    result = RE_TIMESTAMP_PREFIX_WITH_TILDE.sub('', result)
    result = RE_TIMESTAMP_PREFIX.sub('', result)

    result = strip_special_prefix(result)

    result = RE_BRACKET_PREFIX.sub('', result)
    result = RE_NUMBER_PREFIX.sub('', result)
    result = RE_DASH_NUMBER_PREFIX.sub('', result)
    result = RE_DOT_PREFIX.sub('', result)
    result = RE_HYPHEN_PREFIX.sub('', result)

    result = result.replace('／', '/')

    result = re.sub(r'\s+\-\s+', '/', result)
    result = re.sub(r'\s+－\s+', '/', result)
    result = re.sub(r'\s+—\s+', '/', result)

    result = RE_MULTI_SLASH.sub(' / ', result)
    result = re.sub(r'(?:\s*/\s*)+', ' / ', result)

    result = RE_SPACE.sub(' ', result).strip()

    return result

def normalize_to_dash(text):
    if not isinstance(text, str):
        return ""

    result = text.strip()

    if not result:
        return ""

    result = RE_TIMESTAMP_PREFIX_WITH_TILDE.sub('', result)
    result = RE_TIMESTAMP_PREFIX.sub('', result)

    result = strip_special_prefix(result)

    result = RE_BRACKET_PREFIX.sub('', result)
    result = RE_NUMBER_PREFIX.sub('', result)
    result = RE_DASH_NUMBER_PREFIX.sub('', result)
    result = RE_DOT_PREFIX.sub('', result)
    result = RE_HYPHEN_PREFIX.sub('', result)

    result = result.replace('－', '-')
    result = result.replace('—', '-')
    result = result.replace('–', '-')

    return result.strip()

def normalize_for_comparison(text):
    if not isinstance(text, str):
        return ""

    result = text.strip().lower()
    result = re.sub(r'[（(）)【】\[\]『』「」《》〈〉]', '', result)
    result = result.replace('　', '').replace(' ', '')

    return result

def clean_song(text):
    if not isinstance(text, str):
        return ""

    result = text.strip()

    if not result:
        return ""

    result = re.sub(r'^[「『【（(]|[」』】）)]$', '', result)
    result = result.strip('"\'')

    result = strip_special_prefix(result)
    result = strip_end_decorations(result)

    result = re.sub(r'≪≪≪.*?≫≫≫', '', result)

    if not check_special_title(result):
        result = re.sub(r'[（(][^）)]*初[^）)]*[）)]', '', result)
        result = re.sub(r'[（(][^）)]*お披露目[^）)]*[）)]', '', result)
        result = re.sub(r'[（(][^）)]*歌ってみた[^）)]*[）)]', '', result)
        result = re.sub(r'[（(][^）)]*是非ご覧[^）)]*[）)]', '', result)
        result = re.sub(r'[（(][^）)]*仕切り直し[^）)]*[）)]', '', result)
        result = re.sub(r'[（(][^）)]*別Ver[^）)]*[）)]', '', result)
        result = re.sub(r'[（(][^）)]*Ver\s*[）)]', '', result)

        result = re.sub(r'^\s*[\[\(（【『「]+', '', result)
        result = re.sub(r'[\]\)）】』」]+\s*$', '', result)

    result = RE_SPACE.sub(' ', result).strip()

    return result

def clean_artist(text):
    if not isinstance(text, str):
        return ""

    result = text.strip()

    if not result:
        return ""

    result = re.sub(r'\[[^\]]*\]', '', result)
    result = re.sub(r'【[^】]*】', '', result)
    result = re.sub(r'\{[^}]*\}', '', result)
    result = re.sub(r'<[^>]*>', '', result)
    result = re.sub(r'〈[^〉]*〉', '', result)

    result = re.sub(r'\s*（仕切り直し/別Ver）\s*', '', result)
    result = re.sub(r'\s*\(.*?Ver\)\s*', '', result)

    result = RE_YEAR_SUFFIX.sub('', result)
    result = RE_YEAR_JP.sub('', result)
    result = RE_JAPANESE_ERA_YEAR.sub('', result)

    result = clean_artist_stop(result)
    result = strip_end_decorations(result)

    result = RE_SPACE.sub(' ', result).strip()
    result = result.strip(' /｜|,，、')

    result = _close_unmatched_brackets(result)

    return result

def _close_unmatched_brackets(text):
    if not text:
        return text

    open_paren = text.count('(') - text.count(')')
    open_paren_jp = text.count('（') - text.count('）')
    open_bracket = text.count('[') - text.count(']')
    open_bracket_jp = text.count('【') - text.count('】')

    result = text

    if open_paren > 0:
        result += ')' * open_paren
    if open_paren_jp > 0:
        result += '）' * open_paren_jp
    if open_bracket > 0:
        result += ']' * open_bracket
    if open_bracket_jp > 0:
        result += '】' * open_bracket_jp

    return result.strip()

def clean_artist_stop(text):
    if not text:
        return ""

    result = text
    positions = []

    for stop in ARTIST_STOP_CHARS:
        pos = result.find(stop)
        if pos >= 0:
            positions.append(pos)

    if positions:
        result = result[:min(positions)]

    return result.strip()

def check_special_title(text):
    if not text:
        return False
    text = text.strip()
    for pattern in SPECIAL_TITLE_PATTERNS:
        if re.match(pattern, text):
            return True
    return False

def check_special_skip(text):
    if not text:
        return False
    for pattern in SPECIAL_SKIP_PATTERNS:
        if re.match(pattern, text, re.IGNORECASE):
            return True
    return False

def is_remark_artist(text):
    if not text:
        return False
    cleaned = text.strip('()（）')
    for kw in IGNORE_ARTIST_PAREN:
        if kw.lower() in cleaned.lower():
            return True
    return False

def extract_bracket_content(text):
    if not text:
        return ""
    matches = RE_BRACKET_CONTENT.findall(text)
    if not matches:
        return ""
    for item in matches:
        item = item.strip()
        if not item:
            continue
        if any(kw in item for kw in IGNORE_ARTIST_PAREN):
            continue
        return item
    return ""

def is_valid_song(song):
    if not isinstance(song, str):
        return False, "empty"

    song = song.strip()

    if not song:
        return False, "empty"

    if contains_valid_char(song):
        return True, "valid_char"

    if is_symbol_only(song):
        return False, "symbol_only"

    if is_emoji_only(song):
        return False, "emoji_only"

    return False, "invalid"

def split_song_artist_v8(text):
    if not isinstance(text, str):
        return "", ""

    original_text = text.strip()

    if not original_text:
        return "", ""

    if check_special_skip(original_text):
        return "", ""

    if check_special_title(original_text):
        return (clean_song(original_text), "")

    cleaned = strip_special_prefix(original_text)

    if not cleaned:
        return "", ""

    # 1. 全形 slash
    if '／' in cleaned:
        parts = [p.strip() for p in cleaned.split('／') if p.strip()]

        if len(parts) >= 3:
            song = parts[0]
            artist = parts[1]
            artist = re.sub(r'[（(][^）)]*[）)]', '', artist).strip()
            song = clean_song(song)
            artist = clean_artist(artist)
            if song:
                return song, artist
        elif len(parts) >= 2:
            song = parts[0]
            artist = parts[-1]
            artist = re.sub(r'[（(][^）)]*[）)]', '', artist).strip()
            song = clean_song(song)
            artist = clean_artist(artist)
            if song:
                return song, artist

    # 2. 斜線
    if '/' in cleaned:
        parts = [p.strip() for p in cleaned.split('/') if p.strip()]

        if len(parts) >= 3:
            song = parts[0]
            artist = parts[1]
            artist = re.sub(r'[（(][^）)]*[）)]', '', artist).strip()
            song = clean_song(song)
            artist = clean_artist(artist)
            if song:
                return song, artist
        elif len(parts) >= 2:
            song = parts[0]
            artist = parts[-1]

            if is_remark_artist(artist):
                for candidate in reversed(parts[1:-1]):
                    if not is_remark_artist(candidate):
                        artist = candidate
                        break
                else:
                    artist = ""

            artist = re.sub(r'[（(][^）)]*[）)]', '', artist).strip()
            song = clean_song(song)
            artist = clean_artist(artist)
            if song:
                return song, artist

    # 3. dash
    dash_normalized = normalize_to_dash(cleaned)

    dash_patterns = [r'\s*[-－—–]\s*']

    for pattern in dash_patterns:
        parts = re.split(pattern, dash_normalized)
        if len(parts) >= 3:
            song = parts[0].strip()
            artist = parts[1].strip()
            artist = re.sub(r'[（(][^）)]*[）)]', '', artist).strip()
            if song and artist:
                song = clean_song(song)
                artist = clean_artist(artist)
                if song:
                    return song, artist
        elif len(parts) >= 2:
            song = parts[0].strip()
            artist = parts[-1].strip()

            if any(kw in artist for kw in ['作曲', '作詞', '編曲', '歌ってみた', 'カヴァー', 'カバー', 'Cover']):
                continue

            artist = re.sub(r'[（(][^）)]*[）)]', '', artist).strip()

            if len(artist) < 50 and artist:
                song = clean_song(song)
                artist = clean_artist(artist)
                if song and artist:
                    return song, artist

    # 4. ~ 分隔
    for sep in ['〜', '~', '～']:
        if sep in cleaned:
            cleaned_no_time = re.sub(r'[〜~～]\s*\d{1,2}:\d{2}\s*', '', cleaned)
            if sep in cleaned_no_time:
                parts = cleaned_no_time.split(sep)
                if len(parts) >= 2:
                    song = parts[-1].strip()
                    song = clean_song(song)
                    if song:
                        return song, ""

    # 5. 括號
    bracket_song = extract_bracket_content(original_text)
    if bracket_song:
        remaining = RE_BRACKET_REMOVE.sub('', original_text).strip()
        remaining = normalize_content(remaining)
        if remaining:
            return (clean_song(bracket_song), clean_artist(remaining))
        return (clean_song(bracket_song), "")

    m = RE_PAREN_CONTENT.search(original_text)
    if m:
        before = m.group(1).strip()
        bracket = m.group(2).strip()
        if (
            bracket
            and len(bracket) < 50
            and not any(kw in bracket for kw in IGNORE_ARTIST_PAREN)
            and not has_non_song_keyword(bracket)
        ):
            song = clean_song(before)
            artist = clean_artist(bracket)
            if song and artist:
                return song, artist

    # 6. 最後只當 Song
    song = clean_song(cleaned)
    return song, ""

def parse_song_full(raw_content, protected_song_key=""):
    if not isinstance(raw_content, str):
        return "", ""

    raw_content = raw_content.strip()

    if not raw_content:
        return "", ""

    if RE_TIMESTAMP_LINE.match(raw_content):
        return "", ""

    normalized = normalize_content(raw_content)

    if not normalized:
        return "", ""

    song, artist = split_song_artist_v8(normalized)

    song = clean_song(song)
    artist = clean_artist(artist)

    return song, artist

def artist_similarity(a, b):
    if not a or not b:
        return 0.0

    a_clean = normalize_for_comparison(a)
    b_clean = normalize_for_comparison(b)

    if not a_clean or not b_clean:
        return 0.0

    if a_clean == b_clean:
        return 1.0

    if a_clean in b_clean or b_clean in a_clean:
        return 0.95

    return SequenceMatcher(None, a_clean, b_clean).ratio()

SIMILARITY_THRESHOLD = 0.90
DEFAULT_CONFIG = {"similarity_threshold": 90, "review_threshold": 95}

class SongStandardizer:
    """Four-stage standardizer: cache -> alias -> canonical -> difflib similarity."""
    def __init__(self, canonical_map=None, alias_map=None, artist_map=None,
                 artist_by_song=None, cache=None, protected_songs=None,
                 similarity_threshold=90):
        self.canonical_map = {normalize_for_comparison(k): v for k,v in (canonical_map or {}).items()}
        self.alias_map = {normalize_for_comparison(k): v for k,v in (alias_map or {}).items()}
        self.artist_map = {normalize_for_comparison(k): v for k,v in (artist_map or {}).items()}
        self.artist_by_song = artist_by_song or {}
        self.cache = cache if cache is not None else {}
        self.protected_songs = set(protected_songs or [])
        self.similarity_threshold = float(similarity_threshold) / 100 if float(similarity_threshold)>1 else float(similarity_threshold)
        self.stats = defaultdict(int)

    def standardize_artist(self, song, artist):
        if not song: return artist or ""
        candidates = self.artist_by_song.get(normalize_for_comparison(song))
        if not candidates: return artist or ""
        if isinstance(candidates, dict): candidates = Counter(candidates)
        if not isinstance(candidates, Counter): candidates = Counter(candidates)
        common = candidates.most_common(10)
        if not common: return artist or ""
        best_artist = common[0][0]
        if not artist or normalize_for_comparison(artist)==normalize_for_comparison(best_artist): return best_artist
        low=artist.lower()
        if any(x in low for x in ('feat.','feat ','with ')) or '&' in artist or '＆' in artist: return artist
        best, score = artist, 0.0
        for candidate,count in common:
            s=artist_similarity(artist,candidate)+min(count,10)*0.001
            if s>score: best,score=candidate,s
        return best if score>=0.85 else artist

    def process_one(self, content):
        content = content.strip() if isinstance(content,str) else str(content or '').strip()
        empty={"content":content,"song_name":"","artist_name":"","standard_song":"","standard_artist":"","method":"empty","confidence":0.0,"output_type":"skipped"}
        if not content: return empty
        if content in self.cache:
            r=dict(self.cache[content]); r['content']=content; r['method']=r.get('method','cache'); r['output_type']=r.get('output_type','processed'); self.stats['cache']+=1; return r
        protected=next((p for p in self.protected_songs if normalize_for_comparison(p)==normalize_for_comparison(content)),None)
        song,artist=(clean_song(protected), '') if protected else parse_song_full(content)
        valid,reason=is_valid_song(song)
        if not valid:
            r={**empty,'method':f'invalid_{reason}'}; self.stats['skipped']+=1; self.cache[content]=r; return r
        key=normalize_for_comparison(song)
        if key in self.alias_map:
            standard=self.alias_map[key]; standard_artist=self.artist_map.get(key) or artist; method='alias'; confidence=1.0; output='processed'
        elif key in self.canonical_map:
            standard=self.canonical_map[key]; standard_artist=self.standardize_artist(standard,artist); method='exact'; confidence=1.0; output='processed'
        else:
            best,bestscore='',0.0
            for canonical_key,canonical_song in self.canonical_map.items():
                score=SequenceMatcher(None,key,canonical_key).ratio()
                if score>bestscore: best,bestscore=canonical_song,score
            if best and bestscore>=self.similarity_threshold:
                standard=best; standard_artist=self.standardize_artist(best,artist); method='similarity'; confidence=bestscore
                output='processed' if bestscore>=0.95 else 'review'
            else:
                standard=''; standard_artist=''; method='no_match'; confidence=bestscore; output='skipped'
        r={"content":content,"song_name":song,"artist_name":artist,"standard_song":standard,"standard_artist":standard_artist,"method":method,"confidence":confidence,"output_type":output}
        self.cache[content]=r
        self.stats['processed' if output=='processed' else 'review' if output=='review' else 'skipped']+=1
        return r

    def process_batch(self, contents, batch_size=5000):
        if batch_size<1: raise ValueError('batch_size must be positive')
        return [self.process_one(x) for x in contents]


def build_dictionaries(rows):
    """Build Canonical/artist maps from existing website CSV rows (title, artist)."""
    canonical, artists = {}, defaultdict(Counter)
    for row in rows:
        title=(row.get('title') or '').strip(); artist=(row.get('artist') or '').strip()
        key=normalize_for_comparison(title)
        if not key: continue
        canonical.setdefault(key,title)
        if artist: artists[key][artist]+=1
    return canonical, artists


def standardize(records, mode='incremental', *, canonical_map=None, alias_map=None,
                artist_map=None, artist_by_song=None, cache=None, protected_songs=None,
                processed_run_ids=None, similarity_threshold=90):
    """Standardize records. Incremental skips previously processed run IDs; review returns only review rows."""
    if mode not in ('incremental','review'): raise ValueError("mode must be 'incremental' or 'review'")
    processed_run_ids=set(processed_run_ids or [])
    engine=SongStandardizer(canonical_map,alias_map,artist_map,artist_by_song,cache,protected_songs,similarity_threshold)
    output=[]
    for record in records:
        run_id=record.get('run_id')
        if mode=='incremental' and run_id and run_id in processed_run_ids: continue
        raw=record.get('content','')
        result=engine.process_one(raw)
        merged=dict(record); merged.update(result)
        merged['standard_content']=(result['standard_song'] + (' / '+result['standard_artist'] if result['standard_artist'] else ''))
        if mode=='review':
            if result['output_type']=='review': output.append(merged)
        else: output.append(merged)
    return output


def load_cache(path):
    p=Path(path)
    if not p.exists(): return {}
    data=json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(data,dict): raise ValueError('cache must be a JSON object')
    return data


def save_cache(cache,path):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix(p.suffix+'.tmp'); tmp.write_text(json.dumps(cache,ensure_ascii=False,indent=2),encoding='utf-8'); tmp.replace(p)


def artist_similarity(a,b):
    if not a or not b: return 0.0
    return SequenceMatcher(None,normalize_for_comparison(a),normalize_for_comparison(b)).ratio()
