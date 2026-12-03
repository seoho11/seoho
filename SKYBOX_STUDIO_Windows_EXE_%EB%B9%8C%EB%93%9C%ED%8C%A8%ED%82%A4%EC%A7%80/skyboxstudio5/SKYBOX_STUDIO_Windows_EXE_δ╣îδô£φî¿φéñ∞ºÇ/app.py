    def _stop_roblox(self):
        subprocess.run(['taskkill','/F','/IM','RobloxPlayerBeta.exe'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        subprocess.run(['taskkill','/F','/IM','Windows10Universal.exe'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        time.sleep(1.0)

    def apply(self, mode, selected_name):
        self._refresh_roblox_paths()
        sets = [s for s in self.get_skyboxes() if s['isValid']]
        if not sets:
            raise ValueError('적용 가능한 스카이박스가 없습니다. 6면 TEX 세트를 먼저 등록하세요.')
        if mode=='random':
            pool = sets
            if self.settings.get('excludePrevious') and len(sets)>1:
                pool = [s for s in sets if s['name']!=self.last_random] or sets
            chosen = random.choice(pool); self.last_random = chosen['name']
        else:
            chosen = next((s for s in sets if s['name']==selected_name), None)
            if not chosen:
                raise ValueError('스카이박스를 선택하세요.')

        raw_target = (self.settings.get('robloxSkyPath') or '').strip()
        raw_bat = (self.settings.get('skyboxFixBat') or '').strip()
        if not raw_target:
            raise ValueError('설정에서 Roblox content\\sky 폴더 경로를 먼저 지정하세요.')
        if not raw_bat:
            raise ValueError('설정에서 SkyboxFix BAT 파일 경로를 먼저 지정하세요.')
        target = Path(raw_target).expanduser()
        bat = Path(raw_bat).expanduser()
        if not target.exists() or not target.is_dir():
            raise ValueError(f'지정한 Roblox sky 폴더를 찾을 수 없습니다: {target}')
        if not bat.exists() or not bat.is_file() or bat.suffix.lower()!='.bat':
            raise ValueError(f'지정한 SkyboxFix BAT 파일을 찾을 수 없습니다: {bat}')

        roots = self._roblox_roots()
        if self.settings.get('autoClose'):
            self._stop_roblox()
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup = BACKUP_DIR/f'{safe_name(target.parent.parent.name)}_{stamp}'
        backup.mkdir(parents=True, exist_ok=True)
        source = SKY_DIR/chosen['name']; copied = []
        try:
            for src in source.iterdir():
                if src.is_file() and src.suffix.lower()=='.tex':
                    face = face_of(src.name)
                    if not face:
                        continue
                    dest = target/f'sky512_{face}.tex'
                    if dest.exists():
                        shutil.copy2(dest, backup/dest.name)
                    shutil.copy2(src,dest); copied.append(dest.name)
            if len(copied)!=6:
                raise RuntimeError(f'복사된 TEX 파일이 6개가 아닙니다: {len(copied)}개')
        except Exception as e:
            raise RuntimeError(f'TEX 파일 적용 중 오류: {e}\n백업 위치: {backup}')

        try:
            result = subprocess.run(['cmd.exe','/d','/c','call',str(bat)], cwd=str(bat.parent),
                                  capture_output=True, text=True, timeout=180, check=False)
            if result.returncode != 0:
                detail = (result.stderr or result.stdout or '').strip()[-1200:]
                raise RuntimeError(f'BAT 종료 코드 {result.returncode}. {detail}')
        except subprocess.TimeoutExpired:
            raise RuntimeError('SkyboxFix BAT 실행 시간이 180초를 초과해 중단했습니다. TEX 파일은 복사되었으며 원본 백업은 보관되어 있습니다.')
        except Exception as e:
            raise RuntimeError(f'TEX 파일은 복사했지만 SkyboxFix 실행에 실패했습니다: {e}\n백업 위치: {backup}')

        if self.settings.get('autoLaunch'):
            version = roots[0] if roots else target.parent.parent
            exe = version/'RobloxPlayerBeta.exe'
            if exe.exists():
                subprocess.Popen([str(exe)], cwd=str(version))
        return {'ok':True,'name':chosen['name'],
                'message':f'{chosen["name"]} 적용 완료 · TEX 6개 복사 및 SkyboxFix 실행 완료',
                'backup':str(backup),'target':str(target),'bat':str(bat)}

    def open_folder(self):
        os.startfile(str(SKY_DIR))
        return {'ok':True,'message':'스카이박스 폴더를 열었습니다.'}

    def save_settings(self, data):
        keys = ('autoClose','autoLaunch','excludePrevious','accent','bg','text','robloxSkyPath','skyboxFixBat')
        for key in keys:
            if key in data:
                self.settings[key] = data[key]
        self._save(); return {'ok':True,'settings':self.settings}

    def reset_settings(self):
        self.settings = {'autoClose':True,'autoLaunch':True,'excludePrevious':True,
                       'accent':'#5687F5','bg':'#111827','text':'#E8EEF9',
                       'robloxSkyPath':'','skyboxFixBat':''}
        self._save(); return self.settings

    def close(self):
        try:
            webview.windows[0].destroy()
        except Exception:
            pass


if __name__ == '__main__':
    allowed, current_device_id, license_reason = check_license_at_startup()
    if not allowed:
        _license_message(
            f'{license_reason}\n\n이 PC의 등록 ID:\n{current_device_id}\n\n위 ID를 관리자에게 전달해 승인을 요청하세요.',
            'SKYBOX STUDIO - 사용 승인 필요'
        )
        raise SystemExit(0)

    bridge = Bridge()
    webview.create_window('SKYBOX STUDIO', str(RESOURCE_DIR/'ui'/'index.html'), js_api=bridge,
                          width=1180, height=780, min_size=(900,620), background_color='#0B1020')
    webview.start(debug=False)
