; 当前用户安装。仅管理 PcPartnerDesk，不修改其他客户端配置。
#define NameZh "电脑桌面伴侣"
#define Exe "pcpartnerdesk.exe"

[Setup]
AppId={{3C1D2B7A-9E4F-4A68-B5C2-7D8E1F0A6B93}
AppName={#NameZh}
AppVersion={#Version}
AppPublisher=changBin-x
AppPublisherURL=https://github.com/changBin-x/PcPartnerDesk
AppSupportURL=https://github.com/changBin-x/PcPartnerDesk/issues
DefaultDirName={localappdata}\Programs\PcPartnerDesk
DefaultGroupName={#NameZh}
UsePreviousAppDir=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
MinVersion=10.0.22000
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\PcPartnerDesk.SingleInstance
OutputDir={#Destination}
OutputBaseFilename=pcpartnerdesk-{#Release}-windows-x64-setup
SetupIconFile={#IconPath}
UninstallDisplayIcon={app}\{#Exe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
#if FileExists(AddBackslash(CompilerPath) + "Languages\ChineseSimplified.isl")
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#else
Name: "english"; MessagesFile: "compiler:Default.isl"
#endif

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; Flags: unchecked

[Files]
Source: "{#Bundle}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#NameZh}"; Filename: "{app}\{#Exe}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#NameZh}"; Filename: "{app}\{#Exe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#Exe}"; Description: "启动电脑桌面伴侣"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
