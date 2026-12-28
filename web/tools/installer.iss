; 三命合参 · Windows 安装程序（Inno Setup 6）
; 编译：ISCC.exe /DMyAppVersion=2.0.0 web\tools\installer.iss
; 一般不用手动编译：python web/tools/build_release.py 会自动调用 ISCC 并生成 SHA256SUMS.txt。
; 中文向导文本 ChineseSimplified.isl 来自 Inno Setup 社区非官方翻译
; （https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation），仅用于安装向导界面。

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\sanming-hecan"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist\installer"
#endif

#define MyAppName "三命合参"
#define MyAppNameEn "sanming-hecan"
#define MyAppPublisher "Kennyshhy"
#define MyAppExeName "sanming-hecan.exe"
#define MyAppURL "https://github.com/Kennyshhy/bazi-ziwei"

[Setup]
; AppId 固定不变：升级安装靠它识别旧版本并原地覆盖
AppId={{7C3E2B9A-5B1E-4E0B-9F4C-2B7B6B2D9A11}
AppName={#MyAppName} ({#MyAppNameEn})
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName} ({#MyAppNameEn})
VersionInfoDescription={#MyAppName} 安装程序
DefaultDirName={autopf}\{#MyAppNameEn}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
; 默认按当前用户安装到 %LOCALAPPDATA%\Programs，不需要管理员权限（也允许用户在向导里选择为所有用户安装）
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#OutputDir}
OutputBaseFilename=sanming-hecan-setup-{#MyAppVersion}
SetupIconFile=..\static\favicon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} ({#MyAppNameEn})
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; 与 desktop.py 的命名互斥体一致：应用在运行时安装程序会提示先关闭
AppMutex=Local\sanming-hecan-single-instance
CloseApplications=yes
RestartApplications=no
RestartIfNeededByRun=no
SetupLogging=yes

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
; 交互安装：向导完成后直接启动应用
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
; 静默安装（应用内「检查更新 → 立即安装并重启」）：装完自动重启新版本
Filename: "{app}\{#MyAppExeName}"; Flags: nowait; Check: WizardSilent

[UninstallRun]
; 卸载前结束仍在运行的实例（同名互斥体在进程退出后自动释放）
Filename: "{cmd}"; Parameters: "/C taskkill /F /IM {#MyAppExeName} >NUL 2>&1"; Flags: runhidden; RunOnceId: "KillApp"

[UninstallDelete]
; 卸载时清掉更新下载缓存（已下载的安装包）；界面设置与 WebView 缓存保留，避免误删用户数据
Type: filesandordirs; Name: "{localappdata}\sanming-hecan\updates"

[Code]
function IsRealPv(const pv: String): Boolean;
begin
  Result := (pv <> '') and (pv <> '0.0.0.0');
end;

function WebView2Installed(): Boolean;
var
  pv: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', pv) and IsRealPv(pv)) or
    (RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', pv) and IsRealPv(pv)) or
    (RegQueryStringValue(HKCU, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', pv) and IsRealPv(pv));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  // 静默安装（应用内自动更新）不弹任何模态框，否则无人点确定会卡住升级
  if (CurStep = ssPostInstall) and (not WizardSilent) and (not WebView2Installed()) then
    MsgBox('未检测到 Microsoft Edge WebView2 运行时。' + #13#10 +
           'Windows 11 通常自带；若应用启动后无法打开窗口，请安装 WebView2 Evergreen 运行时（https://developer.microsoft.com/microsoft-edge/webview2/）后重试。',
           mbInformation, MB_OK);
end;
