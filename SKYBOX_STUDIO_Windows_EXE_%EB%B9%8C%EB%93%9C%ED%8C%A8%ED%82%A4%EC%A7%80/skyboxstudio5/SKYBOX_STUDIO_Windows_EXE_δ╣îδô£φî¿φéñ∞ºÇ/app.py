from __future__ import annotations
import os, sys, json, re, shutil, zipfile, subprocess, time, random
import urllib.request, urllib.error, uuid, ctypes
from pathlib import Path
from datetime import datetime

try:
    import webview
except ImportError:
    print('pywebview가 설치되지 않았습니다. 빌드된 EXE를 사용하거나 pywebview를 설치하세요.')
    input('Enter를 누르면 종료합니다...')
    raise SystemExit(1)

APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, '_MEIPASS', APP_DIR))
DATA_DIR = APP_DIR / 'data'
SKY_DIR = DATA_DIR / 'Skyboxes'
BACKUP_DIR = DATA_DIR / 'Backups'
CONFIG_FILE = DATA_DIR / 'settings.json'
for p in (SKY_DIR, BACKUP_DIR):
    p.mkdir(parents=True, exist_ok=True)

# 공개 GitHub 저장소의 licenses.json을 매 실행마다 확인합니다.
LICENSE_URL = 'https://raw.githubusercontent.com/seoho11/SKYBOX-STUDIO-LICENSE/main/licenses.json'
LICENSE_TIMEOUT_SECONDS = 10


def _license_message(text: str, title: str = 'SKYBOX STUDIO - 인증') -> None:
    try:
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10)
    except Exception:
        print(text)
        try:
            input('Enter를 누르면 종료합니다...')
        except Exception:
            pass


def _device_id_file() -> Path:
    base = os.environ.get('LOCALAPPDATA')
    if base:
        root = Path(base) / 'SKYBOX_STUDIO'
    else:
        root = Path.home() / '.skybox_studio'
    root.mkdir(parents=True, exist_ok=True)
    return root / 'device_id.txt'


def get_or_create_device_id() -> str:
    path = _device_id_file()
    try:
        value = path.read_text(encoding='utf-8').strip()
        if re.fullmatch(r'[0-9a-fA-F-]{36}', value):
            return value.lower()
    except Exception:
        pass
    value = str(uuid.uuid4())
    path.write_text(value, encoding='utf-8')
    return value


def check_license_at_startup() -> tuple[bool, str, str]:
    device_id = get_or_create_device_id()
    # CDN 캐시로 이전 ON/OFF 값이 오래 보이지 않도록 요청별 쿼리 문자열을 붙입니다.
    url = f'{LICENSE_URL}?v={time.time_ns()}'
    request = urllib.request.Request(url, headers={'User-Agent': 'SKYBOX-STUDIO-License-Check/1.0', 'Cache-Control': 'no-cache'})
    try:
        with urllib.request.urlopen(request, timeout=LICENSE_TIMEOUT_SECONDS) as response:
            raw = response.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            return False, device_id, '인증 목록 파일 크기가 너무 큽니다. 관리자에게 문의하세요.'
        data = json.loads(raw.decode('utf-8-sig'))
        if not isinstance(data, dict) or not isinstance(data.get('users', {}), dict):
            raise ValueError('licenses.json 형식이 올바르지 않습니다.')
        admins = data.get('admins', [])
        if not isinstance(admins, list):
            raise ValueError('admins 항목은 배열이어야 합니다.')
        # 관리자 ID는 users의 OFF 설정과 관계없이 허용합니다.
        if device_id in admins:
            return True, device_id, '관리자 PC 인증 완료'
        users = data.get('users', {})
        status = users.get(device_id, False)
        allowed = status is True or (isinstance(status, dict) and status.get('enabled') is True)
        if allowed:
            return True, device_id, '사용 승인 완료'
        return False, device_id, '이 PC는 아직 승인되지 않았거나 사용 권한이 중지되었습니다.'
    except urllib.error.HTTPError as exc:
        return False, device_id, f'인증 목록을 불러오지 못했습니다. (HTTP {exc.code})\n인터넷 연결과 GitHub 저장소를 확인하세요.'
    except (urllib.error.URLError, TimeoutError, OSError):
        return False, device_id, 'GitHub 인증 서버에 연결할 수 없습니다.\n인터넷 연결을 확인한 뒤 다시 실행하세요.'
    except Exception as exc:
        return False, device_id, f'인증 목록을 확인하는 중 오류가 발생했습니다.\n{exc}'


FACE_ALIASES = {'bk':'bk','back':'bk','dn':'dn','bottom':'dn','ft':'ft','front':'ft','lf':'lf','left':'lf','rt':'rt','right':'rt','up':'up','top':'up'}
REQUIRED = ['bk','dn','ft','lf','rt','up']
