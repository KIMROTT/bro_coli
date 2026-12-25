; 브로콜리 설치 파일 — Inno Setup 6 (사용자 단위 설치, 관리자 권한 불필요)
; 빌드: scripts\build.ps1 -Installer  (또는 ISCC.exe packaging\installer.iss)
; 주의: AppVersion 은 src\broccoli\__init__.py 의 __version__ 과 같게 유지한다 (tests/test_packaging.py 가드).
#define AppName "브로, 콜리"
#define AppExe "Broccoli.exe"
#define AppVersion "0.8.4.1"
#define AppPublisher "브로, 콜리"
#define SourceDir "..\dist\Broccoli"

[Setup]
; AppId 는 재설치·업그레이드 식별자다. 한 번 정한 뒤 바꾸지 않는다 (바꾸면 다른 앱으로 취급된다).
AppId={{8F3B2A64-5C1E-4E0B-9D6A-2B7C4E9F1A35}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
VersionInfoVersion=0.8.4.1
DefaultDirName={autopf}\Broccoli
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Broccoli-Setup-{#AppVersion}
SetupIconFile=..\assets\broccoli.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; 최상위 고지 파일(LICENSE·THIRD_PARTY_NOTICES.md·licenses\)은 dist 폴더 안에 이미 함께 들어 있고 위 재귀 복사로 설치된다.

[InstallDelete]
; v0.5.3: 새 버전에 없는 이전 버전 전용 파일이 남지 않게 PyInstaller 내부 폴더만 비운 뒤 새 파일을 복사한다.
; 대상은 프로그램 폴더({app}) 안뿐 — 사용자 데이터(%LOCALAPPDATA%\Broccoli: 대화·기억·금고)는 건드리지 않는다.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"
Name: "{group}\{#AppName} 제거"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; [UninstallDelete] 없음 — 사용자 데이터(%LOCALAPPDATA%\Broccoli: 대화·기억·스킬·API 키 금고)는 제거 시에도 보존한다.
