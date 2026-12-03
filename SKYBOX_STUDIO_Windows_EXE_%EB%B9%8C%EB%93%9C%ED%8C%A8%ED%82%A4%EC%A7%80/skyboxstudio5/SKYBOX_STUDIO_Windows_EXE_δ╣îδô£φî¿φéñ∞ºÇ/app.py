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


def face_of(filename: str):
    stem = Path(filename).stem.lower()
    m = re.search(r'(?:^|[_\-\.])(bk|back|dn|bottom|ft|front|lf|left|rt|right|up|top)$', stem)
    if not m:
        m = re.search(r'(?:sky\d*[_-]?)(bk|dn|ft|lf|rt|up)$', stem)
    return FACE_ALIASES.get(m.group(1)) if m else None


def safe_name(s: str):
    s = re.sub(r'[\\/:*?"<>|]+', '_', (s or '').strip()).strip(' .')
    return (s[:64] or 'my_skybox')


class Bridge:
    def __init__(self):
        self.settings = self._load_settings()
        self.last_random = ''

    def _load_settings(self):
        defaults = {'autoClose': True, 'autoLaunch': True, 'excludePrevious': True,
                    'accent':'#5687F5', 'bg':'#111827', 'text':'#E8EEF9',
                    'robloxSkyPath':'', 'skyboxFixBat':''}
        try:
            if CONFIG_FILE.exists():
                defaults.update(json.loads(CONFIG_FILE.read_text(encoding='utf-8')))
        except Exception:
            pass
        return defaults

    def _save(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding='utf-8')

    def get_status(self):
        self._refresh_roblox_paths()
        sets = self.get_skyboxes()
        ver = self._roblox_version()
        return {'skyboxes': sets, 'count': len(sets), 'robloxVersion': ver or '설치 경로를 찾을 수 없음',
                'robloxFound': bool(ver), 'skyboxPath': str(SKY_DIR), 'settings': self.settings}

    def get_skyboxes(self):
        result = []
        for folder in sorted([p for p in SKY_DIR.iterdir() if p.is_dir()], key=lambda p:p.name.lower()):
            files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower()=='.tex']
            faces = {face_of(p.name) for p in files}
            missing = [f for f in REQUIRED if f not in faces]
            result.append({'name':folder.name,'files':[{'name':p.name,'size':p.stat().st_size} for p in files], 'isValid':not missing, 'missing':missing})
        return result

    def _extract_files(self, paths):
        collected = []
        for raw in paths:
            p = Path(raw)
            if p.suffix.lower()=='.zip':
                with zipfile.ZipFile(p) as z:
                    for info in z.infolist():
                        if info.is_dir() or Path(info.filename).suffix.lower()!='.tex':
                            continue
                        collected.append((Path(info.filename).name,z.read(info)))
            elif p.suffix.lower()=='.tex':
                collected.append((p.name,p.read_bytes()))
        by_face = {}
        for name,data in collected:
            face = face_of(name)
            if face and face not in by_face:
                by_face[face] = (name,data)
        missing = [f for f in REQUIRED if f not in by_face]
        if missing:
            raise ValueError('6면 TEX 파일을 찾지 못했습니다. 누락: '+', '.join(missing))
        return [by_face[k] for k in REQUIRED]

    def select_files(self):
        result = webview.windows[0].create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True,
            file_types=('TEX and ZIP (*.tex;*.zip)', 'All files (*.*)'))
        return list(result or [])

    def select_sky_folder(self):
        result = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        return str(result[0]) if result else ''

    def select_fix_bat(self):
        result = webview.windows[0].create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False,
            file_types=('Batch files (*.bat)', 'All files (*.*)'))
        return str(result[0]) if result else ''

    def import_skybox(self, name, paths):
        files = self._extract_files(paths)
        base = safe_name(name); final = base; n = 2
        while (SKY_DIR/final).exists():
            final = f'{base}{n}'; n += 1
        dest = SKY_DIR/final; dest.mkdir(parents=True)
        try:
            for fname,data in files:
                (dest/Path(fname).name).write_bytes(data)
        except Exception:
            shutil.rmtree(dest, ignore_errors=True); raise
        return {'ok':True,'name':final,'message':f'{final} 등록 완료'}

    def delete_skybox(self, name):
        target = SKY_DIR/safe_name(name)
        if not target.exists() or not target.is_dir():
            raise ValueError('해당 스카이박스를 찾을 수 없습니다.')
        shutil.rmtree(target)
        return {'ok':True,'message':f'{name} 삭제 완료'}

    def _roblox_roots(self):
        local = os.environ.get('LOCALAPPDATA')
        if not local:
            return []
        base = Path(local)/'Roblox'/'Versions'
        if not base.exists():
            return []
        dirs = [p for p in base.iterdir() if p.is_dir() and (p/'RobloxPlayerBeta.exe').exists()]
        return sorted(dirs, key=lambda p:(p/'RobloxPlayerBeta.exe').stat().st_mtime, reverse=True)

    def _roblox_version(self):
        roots = self._roblox_roots()
        return roots[0].name if roots else None

    def _refresh_roblox_paths(self):
        """Roblox 업데이트로 버전 폴더가 바뀌면 저장된 sky 경로를 최신 폴더로 갱신합니다."""
        roots = self._roblox_roots()
        if not roots:
            return False

        latest_root = roots[0]
        local = os.environ.get('LOCALAPPDATA')
        if not local:
            return False
        versions_base = (Path(local) / 'Roblox' / 'Versions').resolve()

        raw_target = (self.settings.get('robloxSkyPath') or '').strip()
        candidate = None

        if raw_target:
            current_target = Path(raw_target).expanduser()
            try:
                relative = current_target.resolve(strict=False).relative_to(versions_base)
                # Versions\\<버전폴더>\\ 뒤의 하위 경로(content\\sky 등)를 유지합니다.
                if len(relative.parts) >= 2:
                    candidate = latest_root.joinpath(*relative.parts[1:])
            except (ValueError, OSError):
                # Roblox Versions 폴더 밖의 사용자 지정 경로는 자동으로 덮어쓰지 않습니다.
                return False
        else:
            # 아직 경로가 설정되지 않은 경우 기본 Roblox sky 폴더를 자동 탐색합니다.
            candidate = latest_root / 'content' / 'sky'

        if candidate is None or not candidate.is_dir():
            return False

        new_path = str(candidate)
        if new_path != raw_target:
            self.settings['robloxSkyPath'] = new_path
            self._save()
            return True
        return False
