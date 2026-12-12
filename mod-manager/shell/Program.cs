using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Documents;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Shapes;
using WinForms = System.Windows.Forms;

namespace WOPModWorkshop
{
    internal sealed class ModItem
    {
        public string Key; // kind + ":" + id
        public string Kind; // "vehicle" | "script" | "community"
        public string Id;
        public string Name;
        public string Version;
        public string Description;
        public string Directory;
        public bool IsBuiltin;
        public bool ReadOnly;
        public bool OriginalEnabled;
        public bool StagedEnabled;
        public bool Active;
        public bool NeedsRebuild;
        public string RebuildReason = "";
        public string Error;
        public List<string> Badges = new List<string>();
        public List<string> Capabilities = new List<string>();
        public List<Dictionary<string, object>> Vehicles = new List<Dictionary<string, object>>();
        public List<string> LoadoutUnits = new List<string>();
        public List<string> WpcostUnits = new List<string>();
        public bool HasWpcost;
        public int AssetCount;
        public int NativeFileCount;
        public int WeaponPresetCount;
        public int LocalizationCount;
        public List<string> Archives = new List<string>();
        public int PatchCount;
        public bool HasRuntimeConfig;
        public string RuntimeConfigPath;
        public bool RuntimeConfigExists;
        public string ClientVersion;
        public bool VersionCompatible = true;
        public int MemberCount;
        public List<string> Warnings = new List<string>();
        public List<string> IgnoredManifests = new List<string>();
    }

    internal static class Theme
    {
        public static readonly Brush Surface = Freeze("#FCFBF8");
        public static readonly Brush SurfaceHover = Freeze("#F5F4EE");
        public static readonly Brush SelectedFill = Freeze("#EBF1EE");
        public static readonly Brush Border = Freeze("#DCDAD1");
        public static readonly Brush Pine = Freeze("#22544A");
        public static readonly Brush PineTint = Freeze("#E5EFEA");
        public static readonly Brush Slate = Freeze("#43667A");
        public static readonly Brush SlateTint = Freeze("#EAF0F4");
        public static readonly Brush BuiltinGray = Freeze("#7C8783");
        public static readonly Brush BuiltinTint = Freeze("#ECECE6");
        public static readonly Brush Amber = Freeze("#B8651B");
        public static readonly Brush AmberTint = Freeze("#FBF1E6");
        public static readonly Brush AmberBorder = Freeze("#E6C5A3");
        public static readonly Brush Crimson = Freeze("#A63838");
        public static readonly Brush CrimsonTint = Freeze("#FCEEEE");
        public static readonly Brush CrimsonBorder = Freeze("#E6BDBD");
        public static readonly Brush Ink = Freeze("#1C211F");
        public static readonly Brush SecondaryInk = Freeze("#5A6360");
        public static readonly Brush MutedInk = Freeze("#858E8A");
        public static readonly Brush TagFill = Freeze("#EFEFE9");
        public static readonly Brush TagBorder = Freeze("#DAD8CE");

        private static SolidColorBrush Freeze(string hex)
        {
            SolidColorBrush b = (SolidColorBrush)new BrushConverter().ConvertFromString(hex);
            b.Freeze();
            return b;
        }
    }

    internal sealed class EngineResult
    {
        public bool Ok;
        public Dictionary<string, object> Data;
        public string Error;
    }

    internal static class Program
    {
        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 64 * 1024 * 1024 };

        private static string _engineManagerPy;
        private static string _settingsPath;

        [STAThread]
        public static int Main(string[] args)
        {
            string argRoot = null;
            bool smokeTest = false;
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--game-root" && i + 1 < args.Length)
                {
                    argRoot = args[++i];
                }
                else if (args[i] == "--smoke-test")
                {
                    smokeTest = true;
                }
            }

            try
            {
                string appDir = System.IO.Path.Combine(
                    smokeTest ? System.IO.Path.GetTempPath() : Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "WOPModWorkshop");
                Directory.CreateDirectory(appDir);
                _settingsPath = System.IO.Path.Combine(appDir, "settings.json");
                _engineManagerPy = EnsureEngineExtracted(appDir);

                if (smokeTest)
                {
                    Window w = LoadMainWindow();
                    if (w == null) return 2;
                    if (!WorkshopController.CheckPatchPendingRule()) return 4;
                    if (!string.IsNullOrEmpty(argRoot))
                    {
                        EngineResult res = RunEngine(argRoot, "scan", null, false, null);
                        if (!res.Ok) return 3;
                        EngineResult settings = RunEngine(argRoot, "script-settings", null, false, null);
                        if (!settings.Ok) return 5;
                        IList entries = settings.Data["tabs"] as IList;
                        if (entries == null) return 6;
                        if (entries.Count > 0)
                        {
                            ScriptSettingsWindow popup = new ScriptSettingsWindow(null, argRoot, settings.Data);
                            if (popup.TabCount != entries.Count) return 7;
                            popup.Close();
                        }
                    }
                    return 0;
                }

                Application app = new Application();
                app.DispatcherUnhandledException += delegate(object s, System.Windows.Threading.DispatcherUnhandledExceptionEventArgs e)
                {
                    MessageBox.Show(e.Exception.Message, "WOP 模组工坊 - 未捕获异常", MessageBoxButton.OK, MessageBoxImage.Error);
                    e.Handled = true;
                };

                Window mainWin = LoadMainWindow();
                WorkshopController controller = new WorkshopController(mainWin, argRoot);
                controller.Start();
                app.Run(mainWin);
                return 0;
            }
            catch (Exception ex)
            {
                MessageBox.Show(ex.Message + "\n\n" + ex.StackTrace, "WOP 模组工坊启动失败", MessageBoxButton.OK, MessageBoxImage.Error);
                return 1;
            }
        }

        private static string EnsureEngineExtracted(string appDir)
        {
            Assembly asm = Assembly.GetExecutingAssembly();
            using (Stream stream = asm.GetManifestResourceStream("engine.zip"))
            {
                if (stream == null) throw new InvalidOperationException("缺少内嵌引擎资源 engine.zip");
                byte[] zipBytes;
                using (MemoryStream ms = new MemoryStream())
                {
                    stream.CopyTo(ms);
                    zipBytes = ms.ToArray();
                }

                string hashPrefix;
                using (SHA256 sha = SHA256.Create())
                {
                    byte[] digest = sha.ComputeHash(zipBytes);
                    hashPrefix = BitConverter.ToString(digest).Replace("-", "").Substring(0, 12).ToLowerInvariant();
                }

                string targetDir = System.IO.Path.Combine(appDir, "engine-" + hashPrefix);
                string managerPy = System.IO.Path.Combine(targetDir, "manager.py");
                string marker = System.IO.Path.Combine(targetDir, ".ready");
                if (!File.Exists(marker) || !File.Exists(managerPy))
                {
                    string tmpDir = targetDir + ".tmp." + Process.GetCurrentProcess().Id;
                    if (Directory.Exists(tmpDir)) Directory.Delete(tmpDir, true);
                    Directory.CreateDirectory(tmpDir);
                    using (MemoryStream ms = new MemoryStream(zipBytes))
                    using (ZipArchive arc = new ZipArchive(ms, ZipArchiveMode.Read))
                    {
                        foreach (ZipArchiveEntry entry in arc.Entries)
                        {
                            if (string.IsNullOrEmpty(entry.Name)) continue;
                            string dest = System.IO.Path.GetFullPath(System.IO.Path.Combine(tmpDir, entry.FullName));
                            Directory.CreateDirectory(System.IO.Path.GetDirectoryName(dest));
                            entry.ExtractToFile(dest, true);
                        }
                    }
                    File.WriteAllText(System.IO.Path.Combine(tmpDir, ".ready"), hashPrefix, Encoding.UTF8);
                    if (Directory.Exists(targetDir)) Directory.Delete(targetDir, true);
                    Directory.Move(tmpDir, targetDir);
                }
                return managerPy;
            }
        }

        private static Window LoadMainWindow()
        {
            Assembly asm = Assembly.GetExecutingAssembly();
            using (Stream stream = asm.GetManifestResourceStream("MainWindow.xaml"))
            {
                if (stream == null) throw new InvalidOperationException("缺少内嵌界面资源 MainWindow.xaml");
                return (Window)XamlReader.Load(stream);
            }
        }

        public static string LoadSavedGameRoot()
        {
            try
            {
                if (!File.Exists(_settingsPath)) return null;
                Dictionary<string, object> obj = Json.DeserializeObject(File.ReadAllText(_settingsPath, Encoding.UTF8)) as Dictionary<string, object>;
                if (obj != null && obj.ContainsKey("gameRoot"))
                {
                    return Convert.ToString(obj["gameRoot"]);
                }
            }
            catch { }
            return null;
        }

        public static void SaveGameRoot(string path)
        {
            try
            {
                Dictionary<string, object> obj = new Dictionary<string, object>();
                obj["gameRoot"] = path;
                File.WriteAllText(_settingsPath, Json.Serialize(obj), Encoding.UTF8);
            }
            catch { }
        }

        public static string ResolvePythonExe(string gameRoot)
        {
            string embedded = System.IO.Path.Combine(gameRoot, "runtime", "python", "python.exe");
            if (File.Exists(embedded)) return embedded;
            return "python.exe";
        }

        public static EngineResult RunEngine(
            string gameRoot,
            string command,
            object payload,
            bool noProcessCheck,
            Action<int, int, string> onProgress)
        {
            string py = ResolvePythonExe(gameRoot);
            StringBuilder args = new StringBuilder();
            args.Append("-B -X utf8 ");
            args.Append(QuoteArg(_engineManagerPy));
            args.Append(" --game-root ").Append(QuoteArg(gameRoot));
            if (noProcessCheck) args.Append(" --no-process-check");
            if (payload != null) args.Append(" --stdin-json");
            args.Append(" ").Append(command);

            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = py;
            psi.Arguments = args.ToString();
            psi.WorkingDirectory = gameRoot;
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardInput = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.StandardOutputEncoding = Encoding.UTF8;
            psi.StandardErrorEncoding = Encoding.UTF8;
            psi.EnvironmentVariables["PYTHONUTF8"] = "1";
            psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

            StringBuilder stdoutBuf = new StringBuilder();
            StringBuilder stderrPlain = new StringBuilder();

            using (Process proc = new Process())
            {
                proc.StartInfo = psi;
                proc.OutputDataReceived += delegate(object s, DataReceivedEventArgs e)
                {
                    if (e.Data != null) stdoutBuf.AppendLine(e.Data);
                };
                proc.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e)
                {
                    if (e.Data == null) return;
                    if (e.Data.StartsWith("@PROGRESS ", StringComparison.Ordinal))
                    {
                        string raw = e.Data.Substring(10);
                        try
                        {
                            Dictionary<string, object> p = Json.DeserializeObject(raw) as Dictionary<string, object>;
                            if (p != null && onProgress != null)
                            {
                                int step = p.ContainsKey("step") ? Convert.ToInt32(p["step"]) : 0;
                                int total = p.ContainsKey("total") ? Convert.ToInt32(p["total"]) : 4;
                                string msg = p.ContainsKey("message") ? Convert.ToString(p["message"]) : "";
                                onProgress(step, total, msg);
                            }
                        }
                        catch { }
                    }
                    else
                    {
                        stderrPlain.AppendLine(e.Data);
                    }
                };

                proc.Start();
                proc.BeginOutputReadLine();
                proc.BeginErrorReadLine();

                if (payload != null)
                {
                    byte[] bytes = Encoding.UTF8.GetBytes(Json.Serialize(payload));
                    proc.StandardInput.BaseStream.Write(bytes, 0, bytes.Length);
                }
                proc.StandardInput.Close();
                proc.WaitForExit();

                string outText = stdoutBuf.ToString().Trim();
                if (string.IsNullOrEmpty(outText))
                {
                    return new EngineResult
                    {
                        Ok = false,
                        Error = string.IsNullOrEmpty(stderrPlain.ToString().Trim())
                            ? "引擎未返回数据 (exit=" + proc.ExitCode + ")"
                            : stderrPlain.ToString().Trim()
                    };
                }

                try
                {
                    Dictionary<string, object> parsed = Json.DeserializeObject(outText) as Dictionary<string, object>;
                    if (parsed == null)
                    {
                        return new EngineResult { Ok = false, Error = "无法解析引擎输出：\n" + outText };
                    }
                    bool ok = parsed.ContainsKey("ok") && Convert.ToBoolean(parsed["ok"]);
                    if (ok)
                    {
                        return new EngineResult
                        {
                            Ok = true,
                            Data = parsed.ContainsKey("data") ? parsed["data"] as Dictionary<string, object> : new Dictionary<string, object>()
                        };
                    }
                    return new EngineResult
                    {
                        Ok = false,
                        Error = parsed.ContainsKey("error") ? Convert.ToString(parsed["error"]) : "操作失败"
                    };
                }
                catch (Exception ex)
                {
                    return new EngineResult { Ok = false, Error = "解析结果失败：" + ex.Message + "\n" + outText };
                }
            }
        }

        private static string QuoteArg(string value)
        {
            if (string.IsNullOrEmpty(value)) return "\"\"";
            return "\"" + value.Replace("\"", "\\\"") + "\"";
        }
    }

    internal sealed class WorkshopController
    {
        private readonly Window _win;
        private string _gameRoot;
        private bool _busy;
        private bool _suppressUiEvents;

        private string _currentFilter = "all";
        private string _selectedModKey;
        private bool _hasUndo;
        private Dictionary<string, object> _lastScanData;
        private readonly List<ModItem> _allMods = new List<ModItem>();
        private readonly List<ModItem> _visibleMods = new List<ModItem>();

        // Named XAML Controls
        private readonly TextBlock _buildBadgeText;
        private readonly TextBlock _gameRootText;
        private readonly Button _elevateBtn;
        private readonly Button _importBtn;
        private readonly Button _browseRootBtn;
        private readonly Button _refreshBtn;

        private readonly RadioButton _navAll;
        private readonly RadioButton _navVehicle;
        private readonly RadioButton _navScript;
        private readonly RadioButton _navBuiltin;
        private readonly RadioButton _navDiag;
        private readonly TextBlock _countAll;
        private readonly TextBlock _countVehicle;
        private readonly TextBlock _countScript;
        private readonly TextBlock _countBuiltin;

        private readonly Ellipse _processDot;
        private readonly TextBlock _processStatusTitle;
        private readonly TextBlock _processStatusSub;

        private readonly Grid _listViewPanel;
        private readonly ScrollViewer _diagViewPanel;
        private readonly TextBox _searchBox;
        private readonly TextBlock _searchPlaceholder;
        private readonly ToggleButton _filterEnabledChip;
        private readonly ToggleButton _filterChangedChip;
        private readonly Border _precheckBanner;
        private readonly TextBlock _precheckBannerText;
        private readonly ListBox _modListBox;

        private readonly Button _runDoctorBtn;
        private readonly Button _runAutoRepairBtn;
        private readonly Button _exportReportBtn;
        private readonly StackPanel _doctorResultList;
        private readonly StackPanel _patchStatusList;
        private readonly StackPanel _archiveHealthList;
        private readonly Button _repairAclBtn;
        private readonly Button _runVerifyBtn;
        private readonly Button _runCheckCompatBtn;
        private readonly Button _runClogBtn;
        private readonly TextBox _diagLogBox;
        private readonly Button _disableAllBtn;
        private readonly Button _fullStockBtn;

        private readonly StackPanel _inspectorEmpty;
        private readonly ScrollViewer _inspectorBody;
        private readonly Border _inspKindPill;
        private readonly TextBlock _inspKindText;
        private readonly TextBlock _inspTitle;
        private readonly TextBlock _inspMeta;
        private readonly Border _inspAlertBox;
        private readonly TextBlock _inspAlertText;
        private readonly TextBlock _inspDesc;
        private readonly StackPanel _inspSpecs;
        private readonly Button _inspCheckCompatBtn;
        private readonly Button _inspEditCfgBtn;
        private readonly Button _inspResetCfgBtn;
        private readonly Button _inspOpenDirBtn;
        private readonly Button _inspRemoveBtn;

        private readonly TextBlock _footerStatusText;
        private readonly ProgressBar _footerProgress;
        private readonly Button _discardBtn;
        private readonly Button _undoBtn;
        private readonly Button _applyBtn;

        public WorkshopController(Window win, string initialRoot)
        {
            _win = win;
            _gameRoot = DetectInitialRoot(initialRoot);

            _buildBadgeText = (TextBlock)win.FindName("BuildBadgeText");
            _gameRootText = (TextBlock)win.FindName("GameRootText");
            _elevateBtn = (Button)win.FindName("ElevateBtn");
            _importBtn = (Button)win.FindName("ImportBtn");
            _browseRootBtn = (Button)win.FindName("BrowseRootBtn");
            _refreshBtn = (Button)win.FindName("RefreshBtn");

            _navAll = (RadioButton)win.FindName("NavAll");
            _navVehicle = (RadioButton)win.FindName("NavVehicle");
            _navScript = (RadioButton)win.FindName("NavScript");
            _navBuiltin = (RadioButton)win.FindName("NavBuiltin");
            _navDiag = (RadioButton)win.FindName("NavDiag");
            _countAll = (TextBlock)win.FindName("CountAll");
            _countVehicle = (TextBlock)win.FindName("CountVehicle");
            _countScript = (TextBlock)win.FindName("CountScript");
            _countBuiltin = (TextBlock)win.FindName("CountBuiltin");

            _processDot = (Ellipse)win.FindName("ProcessDot");
            _processStatusTitle = (TextBlock)win.FindName("ProcessStatusTitle");
            _processStatusSub = (TextBlock)win.FindName("ProcessStatusSub");

            _listViewPanel = (Grid)win.FindName("ListViewPanel");
            _diagViewPanel = (ScrollViewer)win.FindName("DiagViewPanel");
            _searchBox = (TextBox)win.FindName("SearchBox");
            _searchPlaceholder = (TextBlock)win.FindName("SearchPlaceholder");
            _filterEnabledChip = (ToggleButton)win.FindName("FilterEnabledChip");
            _filterChangedChip = (ToggleButton)win.FindName("FilterChangedChip");
            _precheckBanner = (Border)win.FindName("PrecheckBanner");
            _precheckBannerText = (TextBlock)win.FindName("PrecheckBannerText");
            _modListBox = (ListBox)win.FindName("ModListBox");

            _runDoctorBtn = (Button)win.FindName("RunDoctorBtn");
            _runAutoRepairBtn = (Button)win.FindName("RunAutoRepairBtn");
            _exportReportBtn = (Button)win.FindName("ExportReportBtn");
            _doctorResultList = (StackPanel)win.FindName("DoctorResultList");
            _patchStatusList = (StackPanel)win.FindName("PatchStatusList");
            _archiveHealthList = (StackPanel)win.FindName("ArchiveHealthList");
            _repairAclBtn = (Button)win.FindName("RepairAclBtn");
            _runVerifyBtn = (Button)win.FindName("RunVerifyBtn");
            _runCheckCompatBtn = (Button)win.FindName("RunCheckCompatBtn");
            _runClogBtn = (Button)win.FindName("RunClogBtn");
            _diagLogBox = (TextBox)win.FindName("DiagLogBox");
            _disableAllBtn = (Button)win.FindName("DisableAllBtn");
            _fullStockBtn = (Button)win.FindName("FullStockBtn");

            _inspectorEmpty = (StackPanel)win.FindName("InspectorEmpty");
            _inspectorBody = (ScrollViewer)win.FindName("InspectorBody");
            _inspKindPill = (Border)win.FindName("InspKindPill");
            _inspKindText = (TextBlock)win.FindName("InspKindText");
            _inspTitle = (TextBlock)win.FindName("InspTitle");
            _inspMeta = (TextBlock)win.FindName("InspMeta");
            _inspAlertBox = (Border)win.FindName("InspAlertBox");
            _inspAlertText = (TextBlock)win.FindName("InspAlertText");
            _inspDesc = (TextBlock)win.FindName("InspDesc");
            _inspSpecs = (StackPanel)win.FindName("InspSpecs");
            _inspCheckCompatBtn = (Button)win.FindName("InspCheckCompatBtn");
            _inspEditCfgBtn = (Button)win.FindName("InspEditCfgBtn");
            _inspResetCfgBtn = (Button)win.FindName("InspResetCfgBtn");
            _inspOpenDirBtn = (Button)win.FindName("InspOpenDirBtn");
            _inspRemoveBtn = (Button)win.FindName("InspRemoveBtn");

            _footerStatusText = (TextBlock)win.FindName("FooterStatusText");
            _footerProgress = (ProgressBar)win.FindName("FooterProgress");
            _discardBtn = (Button)win.FindName("DiscardBtn");
            _undoBtn = (Button)win.FindName("UndoBtn");
            _applyBtn = (Button)win.FindName("ApplyBtn");

            WireEvents();
        }

        private void WireEvents()
        {
            _elevateBtn.Click += delegate { RestartAsAdmin(); };
            _refreshBtn.Click += delegate { ReloadScanAsync(false); };
            _browseRootBtn.Click += delegate { PickGameDirectory(); };
            _importBtn.Click += delegate { PickAndImportZips(); };

            RoutedEventHandler navHandler = delegate(object s, RoutedEventArgs e)
            {
                RadioButton rb = s as RadioButton;
                if (rb == null) return;
                _currentFilter = Convert.ToString(rb.Tag);
                bool showDiag = _currentFilter == "diag";
                _listViewPanel.Visibility = showDiag ? Visibility.Collapsed : Visibility.Visible;
                _diagViewPanel.Visibility = showDiag ? Visibility.Visible : Visibility.Collapsed;
                if (!showDiag) RenderModList();
            };
            _navAll.Checked += navHandler;
            _navVehicle.Checked += navHandler;
            _navScript.Checked += navHandler;
            _navBuiltin.Checked += navHandler;
            _navDiag.Checked += navHandler;

            _searchBox.TextChanged += delegate
            {
                _searchPlaceholder.Visibility = string.IsNullOrEmpty(_searchBox.Text) ? Visibility.Visible : Visibility.Collapsed;
                RenderModList();
            };
            _filterEnabledChip.Click += delegate { RenderModList(); };
            _filterChangedChip.Click += delegate { RenderModList(); };

            _modListBox.SelectionChanged += delegate
            {
                if (_suppressUiEvents) return;
                ListBoxItem item = _modListBox.SelectedItem as ListBoxItem;
                if (item != null)
                {
                    _selectedModKey = Convert.ToString(item.Tag);
                    RenderInspector();
                }
            };

            _discardBtn.Click += delegate { DiscardStagedChanges(); };
            _undoBtn.Click += delegate { UndoAsync(); };
            _applyBtn.Click += delegate { ApplyChangesAsync(); };
            ((Button)_win.FindName("ScriptSettingsBtn")).Click += delegate { OpenScriptSettings(); };

            _runDoctorBtn.Click += delegate { RunDiagActionAsync("doctor", "正在执行 14 项实战避坑只读体检..."); };
            _runAutoRepairBtn.Click += delegate { ConfirmAndRunAutoRepairAsync(); };
            _exportReportBtn.Click += delegate { ExportDiagReportAsync(); };
            _repairAclBtn.Click += delegate { RunDiagActionAsync("repair-acl", "正在修复核心目录写权限并清理残留资源锁..."); };
            _runVerifyBtn.Click += delegate { RunDiagActionAsync("verify", "正在校对 6 份 VROMFS 档案与一致指纹..."); };
            _runCheckCompatBtn.Click += delegate { RunDiagActionAsync("check-compat", "正在批量检查全部脚本模组兼容性..."); };
            _runClogBtn.Click += delegate { RunDiagActionAsync("clog-summary", "正在解析最新实战 .clog 日志..."); };
            _disableAllBtn.Click += delegate { RestoreCleanAsync("disable-all"); };
            _fullStockBtn.Click += delegate { RestoreCleanAsync("full-stock"); };

            _inspCheckCompatBtn.Click += delegate { RunSingleScriptCompatAsync(); };
            _inspEditCfgBtn.Click += delegate { OpenSelectedRuntimeConfig(); };
            _inspResetCfgBtn.Click += delegate { ResetSelectedRuntimeConfigAsync(); };
            _inspOpenDirBtn.Click += delegate { OpenSelectedDirectory(); };
            _inspRemoveBtn.Click += delegate { RemoveSelectedModAsync(); };

            _win.DragOver += delegate(object s, DragEventArgs e)
            {
                if (e.Data.GetDataPresent(DataFormats.FileDrop))
                {
                    e.Effects = DragDropEffects.Copy;
                    e.Handled = true;
                }
            };
            _win.Drop += delegate(object s, DragEventArgs e)
            {
                if (_busy) return;
                string[] files = e.Data.GetData(DataFormats.FileDrop) as string[];
                if (files == null || files.Length == 0) return;
                List<string> zips = new List<string>();
                foreach (string f in files)
                {
                    if (f.EndsWith(".zip", StringComparison.OrdinalIgnoreCase) && File.Exists(f))
                        zips.Add(f);
                }
                if (zips.Count > 0) ImportZipsAsync(zips);
            };
        }

        public void Start()
        {
            if (string.IsNullOrEmpty(_gameRoot) || !IsValidGameRoot(_gameRoot))
            {
                _gameRootText.Text = "请选择有效的 WOP 游戏目录（包含 data\\client-build.json）";
                _buildBadgeText.Text = "未连接目录";
                SetFooter("请点击右上角“切换目录”选择 WarThunderOffline_095+ 目录。", false, 0);
                return;
            }
            ReloadScanAsync(true);
        }

        private static bool IsValidGameRoot(string path)
        {
            if (string.IsNullOrEmpty(path) || !Directory.Exists(path)) return false;
            return File.Exists(System.IO.Path.Combine(path, "data", "client-build.json"))
                && File.Exists(System.IO.Path.Combine(path, "backend", "service.py"));
        }

        private static string DetectInitialRoot(string argRoot)
        {
            List<string> candidates = new List<string>();
            if (!string.IsNullOrEmpty(argRoot)) candidates.Add(argRoot);
            string saved = Program.LoadSavedGameRoot();
            if (!string.IsNullOrEmpty(saved)) candidates.Add(saved);

            string exeDir = AppDomain.CurrentDomain.BaseDirectory;
            candidates.Add(exeDir);
            candidates.Add(System.IO.Path.Combine(exeDir, "WarThunderOffline_095+"));
            candidates.Add(System.IO.Path.Combine(exeDir, "WarThunderOffline"));
            candidates.Add(@"D:\WarThunderOffline\WarThunderOffline_095+");
            candidates.Add(@"D:\WarThunderOffline\WarThunderOffline");

            foreach (string c in candidates)
            {
                if (IsValidGameRoot(c)) return System.IO.Path.GetFullPath(c);
            }
            return null;
        }

        private void PickGameDirectory()
        {
            if (_busy) return;
            using (WinForms.FolderBrowserDialog dlg = new WinForms.FolderBrowserDialog())
            {
                dlg.Description = "选择 WOP 离线版游戏根目录（例如 D:\\WarThunderOffline\\WarThunderOffline_095+）";
                if (!string.IsNullOrEmpty(_gameRoot) && Directory.Exists(_gameRoot))
                    dlg.SelectedPath = _gameRoot;
                if (dlg.ShowDialog() == WinForms.DialogResult.OK)
                {
                    if (!IsValidGameRoot(dlg.SelectedPath))
                    {
                        MessageBox.Show("所选目录缺少 data\\client-build.json 或 backend\\service.py，不是有效的 WOP 游戏目录。", "目录无效", MessageBoxButton.OK, MessageBoxImage.Warning);
                        return;
                    }
                    _gameRoot = System.IO.Path.GetFullPath(dlg.SelectedPath);
                    Program.SaveGameRoot(_gameRoot);
                    ReloadScanAsync(true);
                }
            }
        }

        private void RestartAsAdmin()
        {
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = Assembly.GetExecutingAssembly().Location;
                psi.Arguments = !string.IsNullOrEmpty(_gameRoot) ? "--game-root \"" + _gameRoot.Replace("\"", "\\\"") + "\"" : "";
                psi.UseShellExecute = true;
                psi.Verb = "runas";
                Process.Start(psi);
                Application.Current.Shutdown();
            }
            catch (Exception ex)
            {
                MessageBox.Show("无法以管理员身份重启：" + ex.Message, "提权失败", MessageBoxButton.OK, MessageBoxImage.Warning);
            }
        }

        private void SetBusy(bool busy, string statusText, bool showProgress, int step)
        {
            _busy = busy;
            _importBtn.IsEnabled = !busy && !string.IsNullOrEmpty(_gameRoot);
            _browseRootBtn.IsEnabled = !busy;
            _refreshBtn.IsEnabled = !busy && !string.IsNullOrEmpty(_gameRoot);
            _disableAllBtn.IsEnabled = !busy;
            _fullStockBtn.IsEnabled = !busy;
            _runDoctorBtn.IsEnabled = !busy && !string.IsNullOrEmpty(_gameRoot);
            _runAutoRepairBtn.IsEnabled = !busy && !string.IsNullOrEmpty(_gameRoot);
            _exportReportBtn.IsEnabled = !busy && !string.IsNullOrEmpty(_gameRoot);
            _repairAclBtn.IsEnabled = !busy;
            _runVerifyBtn.IsEnabled = !busy;
            _runCheckCompatBtn.IsEnabled = !busy;
            _runClogBtn.IsEnabled = !busy;
            SetFooter(statusText, showProgress, step);
            if (!busy) UpdateCommitButtons();
            else
            {
                _applyBtn.IsEnabled = false;
                _discardBtn.IsEnabled = false;
                _undoBtn.IsEnabled = false;
            }
        }

        private void SetFooter(string message, bool showProgress, int step)
        {
            _footerStatusText.Text = message ?? "";
            _footerProgress.Visibility = showProgress ? Visibility.Visible : Visibility.Collapsed;
            if (showProgress) _footerProgress.Value = step;
        }

        private void ReloadScanAsync(bool resetStaged)
        {
            if (string.IsNullOrEmpty(_gameRoot)) return;
            string root = _gameRoot;
            SetBusy(true, "正在扫描游戏版本、档案基线与模组包...", false, 0);

            Task.Run(delegate
            {
                return Program.RunEngine(root, "scan", null, false, null);
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    if (!res.Ok)
                    {
                        SetBusy(false, "扫描失败：" + res.Error, false, 0);
                        MessageBox.Show(res.Error, "扫描失败", MessageBoxButton.OK, MessageBoxImage.Error);
                        return;
                    }

                    Program.SaveGameRoot(root);
                    ApplyScanData(res.Data, resetStaged);
                    SetBusy(false, BuildReadyFooterSummary(), false, 0);
                });
            });
        }

        private void ApplyScanData(Dictionary<string, object> data, bool resetStaged)
        {
            _lastScanData = data;
            Dictionary<string, bool> previousStaged = new Dictionary<string, bool>();
            if (!resetStaged)
            {
                foreach (ModItem old in _allMods)
                {
                    previousStaged[old.Key] = old.StagedEnabled;
                }
            }

            Dictionary<string, object> build = AsDict(data, "build");
            string displayVer = Str(build, "displayVersion", "WOP");
            string clientVer = Str(build, "clientVersion", "");
            _buildBadgeText.Text = displayVer + " · " + clientVer;
            _gameRootText.Text = Str(build, "gameRoot", _gameRoot);

            Dictionary<string, object> access = AsDict(data, "access");
            bool needsElevation = Bool(access, "needsElevation", false);
            _elevateBtn.Visibility = needsElevation ? Visibility.Visible : Visibility.Collapsed;

            Dictionary<string, object> proc = AsDict(data, "process");
            Dictionary<string, object> lockState = AsDict(data, "lockState");
            bool activeLock = Bool(lockState, "locked", false);
            bool running = Bool(proc, "running", false);
            bool portOpen = Bool(proc, "backendListening", false);
            if (running)
            {
                _processDot.Fill = Theme.Crimson;
                _processStatusTitle.Text = "游戏正在运行";
                _processStatusSub.Text = "应用更改前请先完全退出游戏客户端。";
            }
            else if (portOpen)
            {
                _processDot.Fill = Theme.Amber;
                _processStatusTitle.Text = "43173 服务监听中";
                _processStatusSub.Text = "请先关闭启动器或残留本地服务。";
            }
            else if (activeLock)
            {
                _processDot.Fill = Theme.Amber;
                _processStatusTitle.Text = "资源锁被占用";
                _processStatusSub.Text = "检测到另一进程正在构建档案，请稍候或在诊断页检查锁状态。";
            }
            else
            {
                _processDot.Fill = Theme.Pine;
                _processStatusTitle.Text = "客户端空闲";
                _processStatusSub.Text = needsElevation
                    ? "部分文件需要管理员权限，可点右上角提权重开。"
                    : "支持拖放 .zip 模组包至此窗口导入。";
            }

            _hasUndo = Bool(data, "hasUndo", false);
            _allMods.Clear();

            foreach (Dictionary<string, object> m in AsDictList(data, "vehicleMods"))
            {
                ModItem item = new ModItem();
                item.Kind = "vehicle";
                item.Id = Str(m, "id", "");
                item.Key = "vehicle:" + item.Id;
                item.Name = Str(m, "name", item.Id);
                item.Version = Str(m, "version", "");
                item.Description = Str(m, "description", "");
                item.Directory = Str(m, "directory", "");
                item.IsBuiltin = Bool(m, "isBuiltin", false);
                item.ReadOnly = Bool(m, "readOnly", false);
                item.OriginalEnabled = Bool(m, "enabled", false);
                item.StagedEnabled = (!resetStaged && previousStaged.ContainsKey(item.Key)) ? previousStaged[item.Key] : item.OriginalEnabled;
                item.Active = Bool(m, "active", false);
                item.NeedsRebuild = Bool(m, "needsRebuild", false);
                item.RebuildReason = Str(m, "rebuildReason", "");
                string directErr = Str(m, "error", "");
                string regErr = Str(m, "registryError", "");
                item.Error = !string.IsNullOrEmpty(directErr) ? directErr : (!string.IsNullOrEmpty(regErr) ? ("mod_loader 拒载原因：" + regErr) : "");
                item.Capabilities = AsStrList(m, "capabilities");
                item.Vehicles = AsDictList(m, "vehicles");
                item.LoadoutUnits = AsStrList(m, "loadoutUnits");
                item.WpcostUnits = AsStrList(m, "wpcostUnits");
                item.HasWpcost = Bool(m, "hasWpcost", false);
                item.AssetCount = IntVal(m, "assetCount", 0);
                item.NativeFileCount = IntVal(m, "nativeFileCount", 0);
                item.WeaponPresetCount = IntVal(m, "weaponPresetCount", 0);
                item.LocalizationCount = IntVal(m, "localizationCount", 0);

                if (item.IsBuiltin) item.Badges.Add("官方内置");
                if (item.Vehicles.Count > 0) item.Badges.Add(item.Vehicles.Count + " 台载具");
                if (item.LoadoutUnits.Count > 0) item.Badges.Add("挂载: " + string.Join("/", item.LoadoutUnits.ToArray()));
                else if (item.HasWpcost) item.Badges.Add("wpcost 经济/挂载表");
                if (item.AssetCount > 0 && item.Badges.Count < 3) item.Badges.Add("3D 模型资产");
                _allMods.Add(item);
            }

            foreach (Dictionary<string, object> m in AsDictList(data, "scriptMods"))
            {
                ModItem item = new ModItem();
                item.Kind = "script";
                item.Id = Str(m, "id", "");
                item.Key = "script:" + item.Id;
                item.Name = Str(m, "name", item.Id);
                item.Version = Str(m, "version", "");
                item.Description = Str(m, "description", "");
                item.Directory = Str(m, "directory", "");
                item.IsBuiltin = false;
                item.ReadOnly = false;
                item.OriginalEnabled = Bool(m, "enabled", false);
                item.StagedEnabled = (!resetStaged && previousStaged.ContainsKey(item.Key)) ? previousStaged[item.Key] : item.OriginalEnabled;
                item.Active = Bool(m, "active", false);
                item.NeedsRebuild = Bool(m, "needsRebuild", false);
                item.RebuildReason = Str(m, "rebuildReason", "");
                string directErr = Str(m, "error", "");
                string regErr = Str(m, "registryError", "");
                item.Error = !string.IsNullOrEmpty(directErr) ? directErr : (!string.IsNullOrEmpty(regErr) ? ("mod_loader 拒载原因：" + regErr) : "");
                item.Archives = AsStrList(m, "archives");
                item.PatchCount = IntVal(m, "patchCount", 0);
                item.HasRuntimeConfig = Bool(m, "hasRuntimeConfig", false);
                item.RuntimeConfigPath = Str(m, "runtimeConfigPath", "");
                item.RuntimeConfigExists = Bool(m, "runtimeConfigExists", false);
                item.ClientVersion = Str(m, "clientVersion", "");
                item.VersionCompatible = Bool(m, "versionCompatible", true);

                item.Badges.Add("脚本/AI 叠加");
                if (item.Archives.Count > 0) item.Badges.Add(string.Join(" + ", item.Archives.ToArray()));
                if (item.HasRuntimeConfig) item.Badges.Add("支持热配置");
                _allMods.Add(item);
            }

            foreach (Dictionary<string, object> m in AsDictList(data, "communityMods"))
            {
                ModItem item = new ModItem();
                item.Kind = "community";
                item.Id = Str(m, "id", "");
                item.Key = "community:" + item.Id;
                item.Name = Str(m, "name", item.Id);
                item.Version = Str(m, "version", "");
                item.Description = Str(m, "description", "");
                item.Directory = Str(m, "directory", "");
                item.IsBuiltin = false;
                item.ReadOnly = false;
                item.OriginalEnabled = Bool(m, "enabled", false);
                item.StagedEnabled = (!resetStaged && previousStaged.ContainsKey(item.Key)) ? previousStaged[item.Key] : item.OriginalEnabled;
                item.Active = Bool(m, "active", false);
                item.NeedsRebuild = Bool(m, "needsRebuild", false);
                item.RebuildReason = Str(m, "rebuildReason", "");
                string directErr = Str(m, "error", "");
                string regErr = Str(m, "registryError", "");
                item.Error = !string.IsNullOrEmpty(directErr) ? directErr : (!string.IsNullOrEmpty(regErr) ? ("mod_loader 拒载原因：" + regErr) : "");
                item.Archives = AsStrList(m, "archives");
                item.MemberCount = IntVal(m, "memberCount", 0);
                item.Warnings = AsStrList(m, "warnings");
                item.IgnoredManifests = AsStrList(m, "ignoredManifests");

                item.Badges.Add("社区归档");
                if (item.Archives.Count > 0) item.Badges.Add(string.Join(" + ", item.Archives.ToArray()));
                if (item.MemberCount > 0) item.Badges.Add(item.MemberCount + " 项成员");
                _allMods.Add(item);
            }

            UpdateCounts();
            RenderDiagPanels(data);
            RenderModList();
            RunPrecheckAsync();
            UpdateCommitButtons();
        }

        private void UpdateCounts()
        {
            int vehCount = 0;
            int scrCount = 0;
            int builtinCount = 0;
            foreach (ModItem m in _allMods)
            {
                if (m.IsBuiltin) builtinCount++;
                else if (m.Kind == "vehicle") vehCount++;
                else if (m.Kind == "script") scrCount++;
            }
            _countAll.Text = _allMods.Count.ToString();
            _countVehicle.Text = vehCount.ToString();
            _countScript.Text = scrCount.ToString();
            _countBuiltin.Text = builtinCount.ToString();
        }

        private void RenderModList()
        {
            _suppressUiEvents = true;
            _modListBox.Items.Clear();
            _visibleMods.Clear();

            string query = (_searchBox.Text ?? "").Trim().ToLowerInvariant();
            bool onlyEnabled = _filterEnabledChip.IsChecked == true;
            bool onlyChanged = _filterChangedChip.IsChecked == true;

            foreach (ModItem m in _allMods)
            {
                if (_currentFilter == "vehicle" && !(m.Kind == "vehicle" && !m.IsBuiltin)) continue;
                if (_currentFilter == "script" && m.Kind != "script") continue;
                if (_currentFilter == "builtin" && !m.IsBuiltin) continue;
                if (onlyEnabled && !m.StagedEnabled) continue;
                if (onlyChanged && m.StagedEnabled == m.OriginalEnabled && !(m.StagedEnabled && (!m.Active || m.NeedsRebuild))) continue;

                if (!string.IsNullOrEmpty(query))
                {
                    bool hit = m.Name.ToLowerInvariant().Contains(query)
                            || m.Id.ToLowerInvariant().Contains(query)
                            || m.Description.ToLowerInvariant().Contains(query)
                            || string.Join(" ", m.LoadoutUnits.ToArray()).ToLowerInvariant().Contains(query)
                            || string.Join(" ", m.Badges.ToArray()).ToLowerInvariant().Contains(query);
                    if (!hit) continue;
                }

                _visibleMods.Add(m);
                ListBoxItem lbi = BuildModRowItem(m);
                _modListBox.Items.Add(lbi);
                if (m.Key == _selectedModKey) _modListBox.SelectedItem = lbi;
            }

            if (_modListBox.SelectedItem == null && _modListBox.Items.Count > 0)
            {
                _modListBox.SelectedIndex = 0;
                ListBoxItem first = _modListBox.SelectedItem as ListBoxItem;
                if (first != null) _selectedModKey = Convert.ToString(first.Tag);
            }
            _suppressUiEvents = false;
            RenderInspector();
        }

        private ListBoxItem BuildModRowItem(ModItem m)
        {
            bool selected = m.Key == _selectedModKey;
            bool pendingToggle = m.StagedEnabled != m.OriginalEnabled;
            bool needsRebuild = m.StagedEnabled && m.NeedsRebuild && !m.IsBuiltin;
            bool unbuilt = m.StagedEnabled && !m.Active && !needsRebuild && !m.IsBuiltin;

            Border card = new Border();
            card.Background = selected ? Theme.SelectedFill : Theme.Surface;
            card.BorderBrush = selected ? Theme.Pine : Theme.Border;
            card.BorderThickness = new Thickness(1);
            card.CornerRadius = new CornerRadius(6);
            card.Padding = new Thickness(0);

            Grid outer = new Grid();
            outer.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(4) });
            outer.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            outer.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            // Left accent stripe
            Border stripe = new Border();
            stripe.CornerRadius = new CornerRadius(5, 0, 0, 5);
            stripe.Background = !string.IsNullOrEmpty(m.Error)
                ? Theme.Crimson
                : (m.IsBuiltin ? Theme.BuiltinGray : (m.Kind == "community" ? Theme.Amber : (m.Kind == "script" ? Theme.Slate : Theme.Pine)));
            Grid.SetColumn(stripe, 0);
            outer.Children.Add(stripe);

            // Middle info block
            StackPanel mid = new StackPanel();
            mid.Margin = new Thickness(12, 9, 10, 9);
            Grid.SetColumn(mid, 1);

            WrapPanel titleLine = new WrapPanel { Orientation = Orientation.Horizontal };
            TextBlock nameTb = new TextBlock
            {
                Text = m.Name,
                FontSize = 13.5,
                FontWeight = FontWeights.SemiBold,
                Foreground = Theme.Ink,
                VerticalAlignment = VerticalAlignment.Center
            };
            titleLine.Children.Add(nameTb);

            if (!string.IsNullOrEmpty(m.Version))
            {
                TextBlock verTb = new TextBlock
                {
                    Text = "v" + m.Version,
                    FontFamily = new FontFamily("Cascadia Mono, Consolas"),
                    FontSize = 11.5,
                    Foreground = Theme.SecondaryInk,
                    Margin = new Thickness(8, 0, 0, 0),
                    VerticalAlignment = VerticalAlignment.Center
                };
                titleLine.Children.Add(verTb);
            }

            if (pendingToggle)
            {
                titleLine.Children.Add(MakePill(
                    m.StagedEnabled ? "待启用" : "待停用",
                    Theme.AmberTint, Theme.AmberBorder, Theme.Amber));
            }
            else if (needsRebuild)
            {
                titleLine.Children.Add(MakePill(
                    "待重建生效",
                    Theme.AmberTint, Theme.AmberBorder, Theme.Amber));
            }
            else if (unbuilt)
            {
                titleLine.Children.Add(MakePill(
                    "待同步构建",
                    Theme.AmberTint, Theme.AmberBorder, Theme.Amber));
            }

            if (!string.IsNullOrEmpty(m.Error))
            {
                titleLine.Children.Add(MakePill("清单异常", Theme.CrimsonTint, Theme.CrimsonBorder, Theme.Crimson));
            }

            mid.Children.Add(titleLine);

            TextBlock descTb = new TextBlock
            {
                Text = !string.IsNullOrEmpty(m.Error) ? m.Error : (string.IsNullOrEmpty(m.Description) ? m.Id : m.Description),
                FontSize = 11.5,
                Foreground = !string.IsNullOrEmpty(m.Error) ? Theme.Crimson : Theme.SecondaryInk,
                TextTrimming = TextTrimming.CharacterEllipsis,
                Margin = new Thickness(0, 3, 0, 5)
            };
            mid.Children.Add(descTb);

            StackPanel tagLine = new StackPanel { Orientation = Orientation.Horizontal };
            int shown = 0;
            foreach (string b in m.Badges)
            {
                if (shown >= 3) break;
                Brush tagBg = Theme.TagFill;
                Brush tagFg = Theme.SecondaryInk;
                if (shown == 0 && m.Kind == "script")
                {
                    tagBg = Theme.SlateTint;
                    tagFg = Theme.Slate;
                }
                else if (shown == 0 && m.Kind == "community")
                {
                    tagBg = Theme.AmberTint;
                    tagFg = Theme.Amber;
                }
                tagLine.Children.Add(MakeTag(b, tagBg, tagFg));
                shown++;
            }
            mid.Children.Add(tagLine);
            outer.Children.Add(mid);

            // Right switch
            StackPanel right = new StackPanel
            {
                VerticalAlignment = VerticalAlignment.Center,
                Margin = new Thickness(6, 0, 14, 0)
            };
            Grid.SetColumn(right, 2);

            CheckBox sw = new CheckBox
            {
                Style = (Style)_win.FindResource("FlatSwitch"),
                IsChecked = m.StagedEnabled,
                IsEnabled = !m.ReadOnly && string.IsNullOrEmpty(m.Error)
            };
            sw.Click += delegate(object s, RoutedEventArgs e)
            {
                e.Handled = true;
                m.StagedEnabled = (sw.IsChecked == true);
                _selectedModKey = m.Key;
                RenderModList();
                RunPrecheckAsync();
                UpdateCommitButtons();
            };
            right.Children.Add(sw);
            outer.Children.Add(right);

            card.Child = outer;
            ListBoxItem lbi = new ListBoxItem { Content = card, Tag = m.Key };
            return lbi;
        }

        private static Border MakePill(string text, Brush bg, Brush border, Brush fg)
        {
            return new Border
            {
                Background = bg,
                BorderBrush = border,
                BorderThickness = new Thickness(1),
                CornerRadius = new CornerRadius(3),
                Padding = new Thickness(5, 1, 5, 1),
                Margin = new Thickness(8, 0, 0, 0),
                VerticalAlignment = VerticalAlignment.Center,
                Child = new TextBlock { Text = text, FontSize = 10.5, FontWeight = FontWeights.SemiBold, Foreground = fg }
            };
        }

        private static Border MakeTag(string text, Brush bg, Brush fg)
        {
            return new Border
            {
                Background = bg,
                CornerRadius = new CornerRadius(3),
                Padding = new Thickness(6, 2, 6, 2),
                Margin = new Thickness(0, 0, 6, 0),
                Child = new TextBlock { Text = text, FontSize = 11, Foreground = fg }
            };
        }

        private void RenderInspector()
        {
            ModItem m = _allMods.Find(delegate(ModItem x) { return x.Key == _selectedModKey; });
            if (m == null)
            {
                _inspectorEmpty.Visibility = Visibility.Visible;
                _inspectorBody.Visibility = Visibility.Collapsed;
                return;
            }

            _inspectorEmpty.Visibility = Visibility.Collapsed;
            _inspectorBody.Visibility = Visibility.Visible;

            if (m.IsBuiltin)
            {
                _inspKindPill.Background = Theme.BuiltinTint;
                _inspKindText.Foreground = Theme.Ink;
                _inspKindText.Text = "0.9.5+ 官方内置载具（常驻只读）";
            }
            else if (m.Kind == "community")
            {
                _inspKindPill.Background = Theme.AmberTint;
                _inspKindText.Foreground = Theme.Amber;
                _inspKindText.Text = "社区归档成员叠加（已过平台防火墙）";
            }
            else if (m.Kind == "script")
            {
                _inspKindPill.Background = Theme.SlateTint;
                _inspKindText.Foreground = Theme.Slate;
                _inspKindText.Text = "脚本 / AI 行为模组";
            }
            else
            {
                _inspKindPill.Background = Theme.PineTint;
                _inspKindText.Foreground = Theme.Pine;
                _inspKindText.Text = "载具 / 武器 / 挂载包";
            }

            _inspTitle.Text = m.Name;
            _inspMeta.Text = "ID: " + m.Id + "  |  版本: " + (string.IsNullOrEmpty(m.Version) ? "-" : m.Version);

            if (!string.IsNullOrEmpty(m.Error))
            {
                _inspAlertBox.Visibility = Visibility.Visible;
                _inspAlertBox.Background = Theme.CrimsonTint;
                _inspAlertBox.BorderBrush = Theme.CrimsonBorder;
                _inspAlertText.Foreground = Theme.Crimson;
                _inspAlertText.Text = m.Error;
            }
            else if (m.StagedEnabled && m.NeedsRebuild && !m.IsBuiltin)
            {
                _inspAlertBox.Visibility = Visibility.Visible;
                _inspAlertBox.Background = Theme.AmberTint;
                _inspAlertBox.BorderBrush = Theme.AmberBorder;
                _inspAlertText.Foreground = Theme.Amber;
                _inspAlertText.Text = !string.IsNullOrEmpty(m.RebuildReason)
                    ? (m.RebuildReason + " — 请点击底部“应用更改”重新写入游戏档案。")
                    : "已覆盖导入新版模组包，请点击底部“应用更改”重新写入游戏档案生效。";
            }
            else if (m.StagedEnabled && !m.Active && !m.IsBuiltin)
            {
                _inspAlertBox.Visibility = Visibility.Visible;
                _inspAlertBox.Background = Theme.AmberTint;
                _inspAlertBox.BorderBrush = Theme.AmberBorder;
                _inspAlertText.Foreground = Theme.Amber;
                _inspAlertText.Text = "已勾选启用，点击底部“应用更改”后写入游戏档案生效。";
            }
            else
            {
                _inspAlertBox.Visibility = Visibility.Collapsed;
            }

            _inspDesc.Text = string.IsNullOrEmpty(m.Description) ? "暂无描述。" : m.Description;
            _inspSpecs.Children.Clear();

            string diskStatusText = (m.NeedsRebuild && m.OriginalEnabled)
                ? "待重建生效（已导入新版，尚未写入游戏档案）"
                : (m.Active ? "已写入游戏档案" : "未构建进游戏档案");
            AddSpecRow("当前磁盘状态", diskStatusText);
            if (m.Kind == "vehicle")
            {
                if (m.Vehicles.Count > 0)
                {
                    List<string> vlines = new List<string>();
                    foreach (Dictionary<string, object> v in m.Vehicles)
                    {
                        vlines.Add(Str(v, "displayName", Str(v, "id", "")) + " [" + Str(v, "id", "") + "] (基于 " + Str(v, "base", "") + ")");
                    }
                    AddSpecRow("新增载具 (" + m.Vehicles.Count + ")", string.Join("\n", vlines.ToArray()));
                }
                if (m.LoadoutUnits.Count > 0)
                    AddSpecRow("挂载影响机型", string.Join(", ", m.LoadoutUnits.ToArray()));
                if (m.HasWpcost)
                {
                    string wpLabel = m.WpcostUnits.Count > 0
                        ? "已识别单元：" + string.Join(", ", m.WpcostUnits.ToArray()) + "（支持与不重叠模组自动合并）"
                        : "携带 wpcost.blk（应用时自动按载具块合并）";
                    AddSpecRow("wpcost 挂载/经济表", wpLabel);
                }
                if (m.AssetCount > 0 || m.NativeFileCount > 0 || m.WeaponPresetCount > 0 || m.LocalizationCount > 0)
                {
                    AddSpecRow("资源统计",
                        string.Format("3D 资产 {0} · 原生武器 {1} · 预设 {2} · 本地化表 {3}",
                            m.AssetCount, m.NativeFileCount, m.WeaponPresetCount, m.LocalizationCount));
                }
            }
            else if (m.Kind == "community")
            {
                AddSpecRow("叠加目标归档", m.Archives.Count > 0 ? string.Join(", ", m.Archives.ToArray()) : "-");
                AddSpecRow("差异成员数", m.MemberCount.ToString());
                if (m.IgnoredManifests.Count > 0)
                    AddSpecRow("防火墙自动剥离清单", string.Join(", ", m.IgnoredManifests.ToArray()));
                if (m.Warnings.Count > 0)
                    AddSpecRow("兼容提示", string.Join("\n", m.Warnings.ToArray()));
            }
            else
            {
                AddSpecRow("目标客户端范围", string.IsNullOrEmpty(m.ClientVersion) ? "-" : m.ClientVersion);
                AddSpecRow("修改目标档案", m.Archives.Count > 0 ? string.Join(", ", m.Archives.ToArray()) : "-");
                AddSpecRow("补丁条目数", m.PatchCount.ToString());
                if (m.HasRuntimeConfig)
                    AddSpecRow("热配置路径", m.RuntimeConfigExists ? m.RuntimeConfigPath : "尚未生成（首次应用后自动创建）");
            }

            _inspCheckCompatBtn.Visibility = (m.Kind == "script") ? Visibility.Visible : Visibility.Collapsed;
            _inspEditCfgBtn.Visibility = (m.Kind == "script" && m.HasRuntimeConfig && m.RuntimeConfigExists) ? Visibility.Visible : Visibility.Collapsed;
            _inspResetCfgBtn.Visibility = (m.Kind == "script" && m.HasRuntimeConfig) ? Visibility.Visible : Visibility.Collapsed;
            _inspOpenDirBtn.IsEnabled = !string.IsNullOrEmpty(m.Directory) && Directory.Exists(m.Directory);
            _inspRemoveBtn.Visibility = m.IsBuiltin ? Visibility.Collapsed : Visibility.Visible;
        }

        private void AddSpecRow(string label, string val)
        {
            StackPanel sp = new StackPanel { Margin = new Thickness(0, 0, 0, 8) };
            sp.Children.Add(new TextBlock { Text = label, FontSize = 11, Foreground = Theme.MutedInk });
            sp.Children.Add(new TextBlock
            {
                Text = val,
                FontSize = 12,
                Foreground = Theme.Ink,
                TextWrapping = TextWrapping.Wrap,
                Margin = new Thickness(0, 2, 0, 0)
            });
            _inspSpecs.Children.Add(sp);
        }

        private void RenderDiagPanels(Dictionary<string, object> data)
        {
            _patchStatusList.Children.Clear();
            Dictionary<string, object> patches = AsDict(data, "patches");
            Dictionary<string, object> pItems = AsDict(patches, "items");
            foreach (string key in new[] { "modLoader", "rebuildResources", "serviceGuard", "weaponEntitlements", "navalFleet", "navalRewards", "scriptSession" })
            {
                Dictionary<string, object> item = AsDict(pItems, key);
                if (!pItems.ContainsKey(key)) continue;
                bool applicable = Bool(item, "applicable", true);
                bool patched = Bool(item, "patched", false);
                bool stock = Bool(item, "matchesStock", false);
                string badge = Bool(item, "builtIn", false) ? "原版已支持" : !applicable ? "无需(0.9.5)"
                    : (patched ? "已应用兼容补丁" : (stock ? "纯净原版" : "原版（待首次启用自动备份打补丁）"));
                string label = Str(item, "path", key);
                if (key == "navalFleet") label = "海战舰队编制 (" + label + ")";
                if (key == "navalRewards") label = "海战击沉收益 (" + label + ")";
                if (key == "scriptSession") label = "0.9.6 脚本会话设置 (" + label + ")";
                if (Bool(item, "unsupported", false)) badge = "启动脚本版本待适配";
                AddStatusLine(_patchStatusList, label, badge, (!applicable || patched) ? Theme.Pine : Theme.SecondaryInk);
            }

            _archiveHealthList.Children.Clear();
            foreach (Dictionary<string, object> arc in AsDictList(data, "archives"))
            {
                bool ok = Bool(arc, "ok", false);
                string sha = Str(arc, "actualSHA256", "");
                string shortSha = sha.Length > 12 ? sha.Substring(0, 12) : sha;
                AddStatusLine(_archiveHealthList, Str(arc, "name", ""),
                    Str(arc, "status", "") + (string.IsNullOrEmpty(shortSha) ? "" : "  [" + shortSha + "]"),
                    ok ? Theme.Pine : Theme.Crimson);
            }
        }

        private static void AddStatusLine(StackPanel parent, string leftText, string rightText, Brush rightColor)
        {
            DockPanel dp = new DockPanel { Margin = new Thickness(0, 3, 0, 3) };
            TextBlock right = new TextBlock
            {
                Text = rightText,
                FontFamily = new FontFamily("Cascadia Mono, Consolas"),
                FontSize = 11.5,
                Foreground = rightColor
            };
            DockPanel.SetDock(right, Dock.Right);
            dp.Children.Add(right);
            dp.Children.Add(new TextBlock
            {
                Text = leftText,
                FontFamily = new FontFamily("Cascadia Mono, Consolas"),
                FontSize = 11.5,
                Foreground = Theme.Ink
            });
            parent.Children.Add(dp);
        }

        private void CollectStagedSets(out List<string> vehIds, out List<string> scrIds, out List<string> commIds)
        {
            vehIds = new List<string>();
            scrIds = new List<string>();
            commIds = new List<string>();
            foreach (ModItem m in _allMods)
            {
                if (!m.StagedEnabled) continue;
                if (m.Kind == "vehicle" && !m.IsBuiltin) vehIds.Add(m.Id);
                else if (m.Kind == "script") scrIds.Add(m.Id);
                else if (m.Kind == "community") commIds.Add(m.Id);
            }
        }

        internal static bool HasUnappliedPatches(Dictionary<string, object> data)
        {
            Dictionary<string, object> patches = AsDict(data, "patches");
            return patches.ContainsKey("allPatched") && !Bool(patches, "allPatched", true);
        }

        internal static bool CheckPatchPendingRule()
        {
            Dictionary<string, object> patches = new Dictionary<string, object>();
            Dictionary<string, object> scan = new Dictionary<string, object>();
            scan["patches"] = patches;
            if (HasUnappliedPatches(scan)) return false;
            patches["allPatched"] = false;
            if (!HasUnappliedPatches(scan)) return false;
            patches["allPatched"] = true;
            return !HasUnappliedPatches(scan);
        }

        private bool HasPendingChanges()
        {
            if (HasUnappliedPatches(_lastScanData)) return true;
            foreach (ModItem m in _allMods)
            {
                if (m.IsBuiltin) continue;
                if (m.StagedEnabled != m.OriginalEnabled) return true;
                if (m.StagedEnabled && (!m.Active || m.NeedsRebuild)) return true;
            }
            return false;
        }

        private string BuildReadyFooterSummary()
        {
            int enableCount = 0;
            int disableCount = 0;
            int rebuildCount = 0;
            int unbuiltCount = 0;
            foreach (ModItem m in _allMods)
            {
                if (m.IsBuiltin) continue;
                if (m.StagedEnabled && !m.OriginalEnabled) enableCount++;
                else if (!m.StagedEnabled && m.OriginalEnabled) disableCount++;
                else if (m.StagedEnabled && m.NeedsRebuild) rebuildCount++;
                else if (m.StagedEnabled && !m.Active) unbuiltCount++;
            }
            bool patchesPending = HasUnappliedPatches(_lastScanData);
            if (enableCount == 0 && disableCount == 0 && rebuildCount == 0 && unbuiltCount == 0 && !patchesPending)
                return "就绪 — 所有启停状态与磁盘档案一致。";
            List<string> parts = new List<string>();
            if (enableCount > 0) parts.Add("待启用 +" + enableCount);
            if (disableCount > 0) parts.Add("待停用 -" + disableCount);
            if (rebuildCount > 0) parts.Add("待重建生效 " + rebuildCount);
            if (unbuiltCount > 0) parts.Add("未写入档案 " + unbuiltCount);
            if (patchesPending) parts.Add("兼容补丁待补齐");
            return "有待提交的变更：" + string.Join(" · ", parts.ToArray()) + " — 点击“应用更改”一次性原子构建。";
        }

        private void UpdateCommitButtons()
        {
            bool pending = HasPendingChanges();
            _applyBtn.IsEnabled = !_busy && pending && !string.IsNullOrEmpty(_gameRoot);
            _discardBtn.IsEnabled = !_busy && AnyToggleDiff();
            _undoBtn.IsEnabled = !_busy && _hasUndo && !string.IsNullOrEmpty(_gameRoot);
            if (!_busy) _footerStatusText.Text = BuildReadyFooterSummary();
        }

        private bool AnyToggleDiff()
        {
            foreach (ModItem m in _allMods)
            {
                if (!m.IsBuiltin && m.StagedEnabled != m.OriginalEnabled) return true;
            }
            return false;
        }

        private void DiscardStagedChanges()
        {
            foreach (ModItem m in _allMods) m.StagedEnabled = m.OriginalEnabled;
            RenderModList();
            RunPrecheckAsync();
            UpdateCommitButtons();
        }

        private void RunPrecheckAsync()
        {
            if (string.IsNullOrEmpty(_gameRoot)) return;
            List<string> vehIds;
            List<string> scrIds;
            List<string> commIds;
            CollectStagedSets(out vehIds, out scrIds, out commIds);
            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["vehicleEnabled"] = vehIds;
            payload["scriptEnabled"] = scrIds;
            payload["communityEnabled"] = commIds;
            string root = _gameRoot;

            Task.Run(delegate
            {
                return Program.RunEngine(root, "plan", payload, false, null);
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    if (!res.Ok)
                    {
                        _precheckBanner.Visibility = Visibility.Collapsed;
                        return;
                    }
                    bool ok = Bool(res.Data, "ok", true);
                    List<string> errors = AsStrList(res.Data, "errors");
                    List<string> warnings = AsStrList(res.Data, "warnings");
                    if (!ok && errors.Count > 0)
                    {
                        _precheckBanner.Visibility = Visibility.Visible;
                        _precheckBanner.Background = Theme.CrimsonTint;
                        _precheckBanner.BorderBrush = Theme.CrimsonBorder;
                        _precheckBannerText.Foreground = Theme.Crimson;
                        _precheckBannerText.Text = "冲突预检拦截：" + string.Join("；", errors.ToArray());
                        _applyBtn.IsEnabled = false;
                    }
                    else if (warnings.Count > 0)
                    {
                        _precheckBanner.Visibility = Visibility.Visible;
                        _precheckBanner.Background = Theme.AmberTint;
                        _precheckBanner.BorderBrush = Theme.AmberBorder;
                        _precheckBannerText.Foreground = Theme.Amber;
                        _precheckBannerText.Text = string.Join(" ", warnings.ToArray());
                    }
                    else
                    {
                        _precheckBanner.Visibility = Visibility.Collapsed;
                    }
                });
            });
        }

        private void ApplyChangesAsync()
        {
            if (_busy || string.IsNullOrEmpty(_gameRoot)) return;
            List<string> vehIds;
            List<string> scrIds;
            List<string> commIds;
            CollectStagedSets(out vehIds, out scrIds, out commIds);
            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["vehicleEnabled"] = vehIds;
            payload["scriptEnabled"] = scrIds;
            payload["communityEnabled"] = commIds;
            string root = _gameRoot;

            SetBusy(true, "正在准备应用更改...", true, 0);
            Task.Run(delegate
            {
                return Program.RunEngine(root, "apply", payload, false, delegate(int step, int total, string msg)
                {
                    _win.Dispatcher.BeginInvoke((Action)delegate { SetFooter(msg, true, step); });
                });
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    SetBusy(false, res.Ok ? "全部模组已成功构建并校验通过。" : "应用失败", false, 0);
                    if (!res.Ok)
                    {
                        MessageBox.Show(res.Error, "应用更改失败", MessageBoxButton.OK, MessageBoxImage.Error);
                        return;
                    }
                    ReloadScanAsync(true);
                });
            });
        }

        private void UndoAsync()
        {
            if (_busy || string.IsNullOrEmpty(_gameRoot)) return;
            string root = _gameRoot;
            SetBusy(true, "正在回滚至上一次已应用的配置快照...", true, 0);
            Task.Run(delegate
            {
                return Program.RunEngine(root, "undo", null, false, delegate(int step, int total, string msg)
                {
                    _win.Dispatcher.BeginInvoke((Action)delegate { SetFooter(msg, true, step); });
                });
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    SetBusy(false, res.Ok ? "已撤销上次更改并校验通过。" : "撤销失败", false, 0);
                    if (!res.Ok)
                    {
                        MessageBox.Show(res.Error, "撤销失败", MessageBoxButton.OK, MessageBoxImage.Error);
                        return;
                    }
                    ReloadScanAsync(true);
                });
            });
        }

        private void RestoreCleanAsync(string mode)
        {
            if (_busy || string.IsNullOrEmpty(_gameRoot)) return;
            string prompt = mode == "full-stock"
                ? "确认“完全还原纯净原版”吗？\n将停用全部脚本与载具模组，将用户模组归档到 work/unified-manager/archived-mods/，并按原版备份还原适用的兼容补丁文件，方便后续 WtSynth 增量升级（玩家 Save 存档绝不会丢失）。"
                : "确认“一键关闭全部模组”吗？\n将停用全部用户模组并恢复官方纯净档案，但保留 Mod 文件夹及登录防崩溃保护补丁。";
            if (MessageBox.Show(prompt, "确认纯净还原", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes)
                return;

            string root = _gameRoot;
            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["mode"] = mode;
            SetBusy(true, "正在还原纯净基线...", true, 0);
            Task.Run(delegate
            {
                return Program.RunEngine(root, "restore-clean", payload, false, delegate(int step, int total, string msg)
                {
                    _win.Dispatcher.BeginInvoke((Action)delegate { SetFooter(msg, true, step); });
                });
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    SetBusy(false, res.Ok ? "已完成纯净还原与全量校验。" : "还原失败", false, 0);
                    if (!res.Ok)
                    {
                        MessageBox.Show(res.Error, "还原失败", MessageBoxButton.OK, MessageBoxImage.Error);
                        return;
                    }
                    ReloadScanAsync(true);
                });
            });
        }

        private void PickAndImportZips()
        {
            if (_busy || string.IsNullOrEmpty(_gameRoot)) return;
            Microsoft.Win32.OpenFileDialog dlg = new Microsoft.Win32.OpenFileDialog();
            dlg.Title = "选择要导入的 WOP 模组 ZIP 包（支持载具/挂载/脚本模组多选）";
            dlg.Filter = "WOP 模组压缩包 (*.zip)|*.zip";
            dlg.Multiselect = true;
            if (dlg.ShowDialog() == true && dlg.FileNames.Length > 0)
            {
                ImportZipsAsync(new List<string>(dlg.FileNames));
            }
        }

        private void ImportZipsAsync(List<string> paths)
        {
            string root = _gameRoot;
            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["zips"] = paths;
            SetBusy(true, "正在校验并导入 " + paths.Count + " 个 ZIP 模组包...", false, 0);

            Task.Run(delegate
            {
                return Program.RunEngine(root, "import", payload, false, null);
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    bool hasRebuildNotice = false;
                    if (res.Ok && res.Data != null)
                    {
                        foreach (Dictionary<string, object> imp in AsDictList(res.Data, "imported"))
                        {
                            if (Bool(imp, "needsRebuild", false))
                            {
                                hasRebuildNotice = true;
                                break;
                            }
                        }
                    }
                    string doneText = hasRebuildNotice
                        ? "新版模组已覆盖导入，请点击底部“应用更改”重新写入游戏档案生效。"
                        : "ZIP 导入完成。";
                    SetBusy(false, res.Ok ? doneText : "导入失败", false, 0);
                    if (!res.Ok)
                    {
                        MessageBox.Show(res.Error, "导入模组失败", MessageBoxButton.OK, MessageBoxImage.Error);
                        return;
                    }
                    ReloadScanAsync(true);
                });
            });
        }

        private void RemoveSelectedModAsync()
        {
            ModItem m = _allMods.Find(delegate(ModItem x) { return x.Key == _selectedModKey; });
            if (m == null || m.IsBuiltin) return;
            if (m.OriginalEnabled || m.Active)
            {
                MessageBox.Show("请先关闭此模组开关并点击“应用更改”，然后再执行移除。", "需先停用", MessageBoxButton.OK, MessageBoxImage.Information);
                return;
            }
            if (MessageBox.Show("确定要永久移除模组 [" + m.Name + "] 吗？", "移除模组", MessageBoxButton.YesNo, MessageBoxImage.Warning) != MessageBoxResult.Yes)
                return;

            string root = _gameRoot;
            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["kind"] = m.Kind;
            payload["id"] = m.Id;
            SetBusy(true, "正在移除模组 " + m.Id + "...", false, 0);

            Task.Run(delegate
            {
                return Program.RunEngine(root, "remove", payload, false, null);
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    SetBusy(false, res.Ok ? "已移除模组。" : "移除失败", false, 0);
                    if (!res.Ok)
                    {
                        MessageBox.Show(res.Error, "移除失败", MessageBoxButton.OK, MessageBoxImage.Error);
                        return;
                    }
                    _selectedModKey = null;
                    ReloadScanAsync(true);
                });
            });
        }

        private void ConfirmAndRunAutoRepairAsync()
        {
            if (_busy || string.IsNullOrEmpty(_gameRoot)) return;
            MessageBoxResult confirm = MessageBox.Show(
                "将按当前已勾选的模组安全执行可逆修复：\n"
                + "- 修复关键档案写权限并清理残留资源锁\n"
                + "- 补齐或升级 0.9.5+ 最小兼容补丁（含登录保护、Mod 挂载校验与海战舰队编制与击沉收益）\n"
                + "- 清理未归属孤儿资产，并在必要时重做 SLIM_ZST 词表校准与全量构建\n\n"
                + "绝不修改玩家 Save 存档，也不会擅自修改您的模组开关。是否继续？",
                "尝试一键修复",
                MessageBoxButton.YesNo,
                MessageBoxImage.Question);
            if (confirm != MessageBoxResult.Yes) return;
            RunDiagActionAsync("auto-repair", "正在尝试安全自动修复并复检...");
        }

        private void ExportDiagReportAsync()
        {
            if (_busy || string.IsNullOrEmpty(_gameRoot)) return;
            string root = _gameRoot;
            string defaultDir = System.IO.Path.Combine(root, "work", "unified-manager", "reports");
            try
            {
                if (!Directory.Exists(defaultDir)) Directory.CreateDirectory(defaultDir);
            }
            catch { }

            Microsoft.Win32.SaveFileDialog dlg = new Microsoft.Win32.SaveFileDialog();
            dlg.Title = "导出 WOP 模组工坊排障报告（已自动隐私脱敏）";
            dlg.Filter = "Markdown 诊断报告 (*.md)|*.md|所有文件 (*.*)|*.*";
            dlg.DefaultExt = ".md";
            dlg.InitialDirectory = Directory.Exists(defaultDir) ? defaultDir : root;
            dlg.FileName = "WOP-诊断报告-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".md";
            if (dlg.ShowDialog() != true) return;

            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["output"] = dlg.FileName;
            SetBusy(true, "正在执行只读体检并生成隐私脱敏报告...", false, 0);

            Task.Run(delegate
            {
                return Program.RunEngine(root, "export-report", payload, false, null);
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    SetBusy(false, res.Ok ? "排障报告已生成。" : "生成报告失败", false, 0);
                    if (!res.Ok)
                    {
                        _diagLogBox.Text = "导出报告失败：\n" + res.Error;
                        MessageBox.Show(res.Error, "导出失败", MessageBoxButton.OK, MessageBoxImage.Error);
                        return;
                    }
                    string savedPath = Str(res.Data, "path", dlg.FileName);
                    Dictionary<string, object> sum = AsDict(res.Data, "summary");
                    _diagLogBox.Text = string.Format(
                        "[排障报告已导出（已脱敏）]\n路径: {0}\n大小: {1} 字节 | 状态: {2} (通过 {3} / 警告 {4} / 异常 {5})",
                        savedPath,
                        IntVal(res.Data, "sizeBytes", 0),
                        Str(res.Data, "overall", ""),
                        IntVal(sum, "ok", 0),
                        IntVal(sum, "warn", 0),
                        IntVal(sum, "error", 0));
                    if (MessageBox.Show("排障报告已保存至：\n" + savedPath + "\n\n是否在文件资源管理器中定位该文件？",
                        "导出成功", MessageBoxButton.YesNo, MessageBoxImage.Information) == MessageBoxResult.Yes)
                    {
                        Process.Start("explorer.exe", "/select,\"" + savedPath + "\"");
                    }
                });
            });
        }

        private void RunDiagActionAsync(string cmd, string busyMsg)
        {
            if (_busy || string.IsNullOrEmpty(_gameRoot)) return;
            string root = _gameRoot;
            bool showBar = (cmd == "auto-repair");
            SetBusy(true, busyMsg, showBar, 0);
            Task.Run(delegate
            {
                return Program.RunEngine(root, cmd, null, false, delegate(int step, int total, string msg)
                {
                    if (showBar) _win.Dispatcher.BeginInvoke((Action)delegate { SetFooter(msg, true, step); });
                });
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    SetBusy(false, res.Ok ? "诊断完成。" : "诊断发现异常", false, 0);
                    if (!res.Ok)
                    {
                        _diagLogBox.Text = "错误：\n" + res.Error;
                        return;
                    }
                    FormatDiagOutput(cmd, res.Data);
                    if (cmd == "verify" || cmd == "repair-acl" || cmd == "auto-repair") ReloadScanAsync(false);
                });
            });
        }

        private void RenderDoctorChecks(Dictionary<string, object> doctorData)
        {
            _doctorResultList.Children.Clear();
            Dictionary<string, object> sum = AsDict(doctorData, "summary");
            if (sum.Count > 0)
            {
                TextBlock header = new TextBlock
                {
                    Text = string.Format("共 {0} 项检查：通过 {1} · 信息 {2} · 警告 {3} · 异常 {4}（可一键修复 {5} 项）",
                        IntVal(sum, "total", 0), IntVal(sum, "ok", 0), IntVal(sum, "info", 0),
                        IntVal(sum, "warn", 0), IntVal(sum, "error", 0), IntVal(sum, "repairable", 0)),
                    FontSize = 12,
                    FontWeight = FontWeights.SemiBold,
                    Foreground = IntVal(sum, "error", 0) > 0 ? Theme.Crimson : (IntVal(sum, "warn", 0) > 0 ? Theme.Amber : Theme.Pine),
                    Margin = new Thickness(0, 0, 0, 6)
                };
                _doctorResultList.Children.Add(header);
            }

            foreach (Dictionary<string, object> chk in AsDictList(doctorData, "checks"))
            {
                string st = Str(chk, "status", "ok");
                string badgeText = "通过";
                Brush pillBg = Theme.PineTint;
                Brush pillBorder = Theme.PineTint;
                Brush pillFg = Theme.Pine;
                if (st == "warn")
                {
                    badgeText = "警告";
                    pillBg = Theme.AmberTint;
                    pillBorder = Theme.AmberBorder;
                    pillFg = Theme.Amber;
                }
                else if (st == "error")
                {
                    badgeText = "异常";
                    pillBg = Theme.CrimsonTint;
                    pillBorder = Theme.CrimsonBorder;
                    pillFg = Theme.Crimson;
                }
                else if (st == "info")
                {
                    badgeText = "信息";
                    pillBg = Theme.SlateTint;
                    pillBorder = Theme.TagBorder;
                    pillFg = Theme.Slate;
                }

                DockPanel row = new DockPanel { Margin = new Thickness(0, 3, 0, 3) };
                Border pill = MakePill(badgeText, pillBg, pillBorder, pillFg);
                pill.Margin = new Thickness(0, 0, 8, 0);
                DockPanel.SetDock(pill, Dock.Left);
                row.Children.Add(pill);

                TextBlock titleTb = new TextBlock
                {
                    Text = Str(chk, "title", "") + " — ",
                    FontSize = 12,
                    FontWeight = FontWeights.SemiBold,
                    Foreground = Theme.Ink,
                    VerticalAlignment = VerticalAlignment.Center
                };
                DockPanel.SetDock(titleTb, Dock.Left);
                row.Children.Add(titleTb);

                TextBlock sumTb = new TextBlock
                {
                    Text = Str(chk, "summary", ""),
                    FontSize = 12,
                    Foreground = st == "error" ? Theme.Crimson : (st == "warn" ? Theme.Amber : Theme.SecondaryInk),
                    TextWrapping = TextWrapping.Wrap,
                    VerticalAlignment = VerticalAlignment.Center
                };
                row.Children.Add(sumTb);
                _doctorResultList.Children.Add(row);
            }
        }

        private void FormatDiagOutput(string cmd, Dictionary<string, object> data)
        {
            StringBuilder sb = new StringBuilder();
            if (cmd == "doctor")
            {
                RenderDoctorChecks(data);
                Dictionary<string, object> sum = AsDict(data, "summary");
                sb.AppendLine(string.Format("[14 项排雷体检完成] 总体: {0} | 通过={1} 信息={2} 警告={3} 异常={4} 可一键修复={5}",
                    Str(data, "overall", ""),
                    IntVal(sum, "ok", 0), IntVal(sum, "info", 0), IntVal(sum, "warn", 0),
                    IntVal(sum, "error", 0), IntVal(sum, "repairable", 0)));
                foreach (Dictionary<string, object> chk in AsDictList(data, "checks"))
                {
                    string st = Str(chk, "status", "ok");
                    if (st == "ok") continue;
                    sb.AppendLine(string.Format(" - [{0}] {1}: {2}", st.ToUpperInvariant(), Str(chk, "title", ""), Str(chk, "summary", "")));
                    foreach (string d in AsStrList(chk, "details")) sb.AppendLine("     * " + d);
                    string adv = Str(chk, "advice", "");
                    if (!string.IsNullOrEmpty(adv)) sb.AppendLine("     -> 建议: " + adv);
                }
            }
            else if (cmd == "auto-repair")
            {
                Dictionary<string, object> rep = AsDict(data, "report");
                if (rep.Count > 0) RenderDoctorChecks(rep);
                Dictionary<string, object> bSum = AsDict(data, "beforeSummary");
                Dictionary<string, object> aSum = AsDict(data, "afterSummary");
                sb.AppendLine(string.Format("[自动修复完成] 修复前异常={0}/警告={1} -> 修复后异常={2}/警告={3}",
                    IntVal(bSum, "error", 0), IntVal(bSum, "warn", 0),
                    IntVal(aSum, "error", 0), IntVal(aSum, "warn", 0)));
                List<string> acts = AsStrList(data, "actions");
                sb.AppendLine("已执行动作 (" + acts.Count + "):");
                if (acts.Count == 0) sb.AppendLine(" - 无需修改，当前已处于健康状态。");
                foreach (string a in acts) sb.AppendLine(" - " + a);
                List<string> skips = AsStrList(data, "skipped");
                if (skips.Count > 0)
                {
                    sb.AppendLine("需人工处理的剩余项:");
                    foreach (string sk in skips) sb.AppendLine(" ! " + sk);
                }
            }
            else if (cmd == "verify")
            {
                sb.AppendLine("[全量校验通过] 指纹: " + Str(data, "modsFingerprint", ""));
                sb.AppendLine("已加载包: " + string.Join(", ", AsStrList(data, "loadedPackages").ToArray()));
            }
            else if (cmd == "repair-acl")
            {
                bool cleared = Bool(data, "clearedStaleLock", false);
                List<string> fixedItems = AsStrList(data, "fixed");
                List<string> failedItems = AsStrList(data, "failed");
                Dictionary<string, object> acc = AsDict(data, "accessAfter");
                sb.AppendLine("[权限与残留锁修复完成]");
                sb.AppendLine("清理残留锁: " + (cleared ? "已清除" : "未发现残留锁"));
                sb.AppendLine("修复写权限项 (" + fixedItems.Count + "): " + (fixedItems.Count > 0 ? string.Join(", ", fixedItems.ToArray()) : "无"));
                if (failedItems.Count > 0)
                    sb.AppendLine("仍无法修复项: " + string.Join("; ", failedItems.ToArray()));
                sb.AppendLine("修复后可写状态: " + (Bool(acc, "writable", false) ? "全部可写" : "仍需管理员权限"));
            }
            else if (cmd == "check-compat")
            {
                bool allOk = Bool(data, "allCompatible", false);
                sb.AppendLine("脚本兼容总结果: " + (allOk ? "全部通过" : "存在不兼容项"));
                foreach (Dictionary<string, object> r in AsDictList(data, "results"))
                {
                    Dictionary<string, object> sum = AsDict(r, "summary");
                    sb.AppendLine(string.Format(" - {0} (v{1}): compatible={2}, bad={3}, checks={4}",
                        Str(r, "id", ""), Str(r, "version", ""),
                        Bool(r, "compatible", false),
                        IntVal(sum, "bad", 0), IntVal(sum, "totalChecks", 0)));
                    if (r.ContainsKey("error")) sb.AppendLine("   错误: " + Str(r, "error", ""));
                }
            }
            else if (cmd == "clog-summary")
            {
                if (!Bool(data, "found", false))
                {
                    sb.AppendLine(Str(data, "message", "未找到 .clog 日志。"));
                }
                else
                {
                    sb.AppendLine("日志文件: " + Str(data, "path", ""));
                    sb.AppendLine("解码方式: " + Str(data, "decodedVia", "") + "  |  命中行: " + IntVal(data, "totalMatched", 0));
                    sb.AppendLine("----------------------------------------");
                    foreach (string line in AsStrList(data, "lines")) sb.AppendLine(line);
                }
            }
            _diagLogBox.Text = sb.ToString();
        }

        private void RunSingleScriptCompatAsync()
        {
            ModItem m = _allMods.Find(delegate(ModItem x) { return x.Key == _selectedModKey && x.Kind == "script"; });
            if (m == null || _busy) return;
            string root = _gameRoot;
            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["ids"] = new[] { m.Id };
            SetBusy(true, "正在对 " + m.Id + " 执行静态兼容预检...", false, 0);
            Task.Run(delegate
            {
                return Program.RunEngine(root, "check-compat", payload, false, null);
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    SetBusy(false, res.Ok ? "预检完成。" : "预检失败", false, 0);
                    if (!res.Ok)
                    {
                        MessageBox.Show(res.Error, "预检失败", MessageBoxButton.OK, MessageBoxImage.Error);
                        return;
                    }
                    List<Dictionary<string, object>> results = AsDictList(res.Data, "results");
                    if (results.Count == 0) return;
                    Dictionary<string, object> r = results[0];
                    bool ok = Bool(r, "compatible", false);
                    Dictionary<string, object> sum = AsDict(r, "summary");
                    string msg = ok
                        ? string.Format("{0} v{1} 兼容当前客户端！\n总检查项: {2}，未命中: {3}。",
                            m.Id, m.Version, IntVal(sum, "totalChecks", 0), IntVal(sum, "bad", 0))
                        : "不兼容或存在异常：\n" + Str(r, "error", "请检查锚点日志。");
                    MessageBox.Show(msg, "脚本兼容预检", MessageBoxButton.OK, ok ? MessageBoxImage.Information : MessageBoxImage.Warning);
                });
            });
        }

        private void OpenScriptSettings()
        {
            if (_busy || string.IsNullOrEmpty(_gameRoot)) return;
            string root = _gameRoot;
            SetBusy(true, "正在读取脚本设置…", false, 0);
            Task.Run(delegate { return Program.RunEngine(root, "script-settings", null, false, null); })
                .ContinueWith(delegate(Task<EngineResult> task)
                {
                    _win.Dispatcher.Invoke(delegate
                    {
                        EngineResult result = task.Result;
                        SetBusy(false, "", false, 0);
                        if (!result.Ok)
                        {
                            MessageBox.Show(_win, result.Error, "离线脚本设置", MessageBoxButton.OK, MessageBoxImage.Error);
                            return;
                        }
                        if (AsDictList(result.Data, "tabs").Count == 0)
                        {
                            MessageBox.Show(_win, "请先启用空战编队或海战模组并应用更改。", "离线脚本设置");
                            return;
                        }
                        new ScriptSettingsWindow(_win, root, result.Data).ShowDialog();
                    });
                });
        }

        private void OpenSelectedRuntimeConfig()
        {
            ModItem m = _allMods.Find(delegate(ModItem x) { return x.Key == _selectedModKey; });
            if (m != null && !string.IsNullOrEmpty(m.RuntimeConfigPath) && File.Exists(m.RuntimeConfigPath))
            {
                Process.Start(new ProcessStartInfo { FileName = m.RuntimeConfigPath, UseShellExecute = true });
            }
        }

        private void ResetSelectedRuntimeConfigAsync()
        {
            ModItem m = _allMods.Find(delegate(ModItem x) { return x.Key == _selectedModKey && x.Kind == "script"; });
            if (m == null || _busy) return;
            if (MessageBox.Show("确认将 " + m.Id + " 的热配置重置为模组默认值？", "重置热配置", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes)
                return;

            string root = _gameRoot;
            Dictionary<string, object> payload = new Dictionary<string, object>();
            payload["id"] = m.Id;
            SetBusy(true, "正在重置热配置...", false, 0);
            Task.Run(delegate
            {
                return Program.RunEngine(root, "reset-config", payload, false, null);
            }).ContinueWith(delegate(Task<EngineResult> t)
            {
                _win.Dispatcher.Invoke(delegate
                {
                    EngineResult res = t.Result;
                    SetBusy(false, res.Ok ? "已恢复默认热配置。" : "重置失败", false, 0);
                    if (!res.Ok) MessageBox.Show(res.Error, "重置失败", MessageBoxButton.OK, MessageBoxImage.Error);
                    else ReloadScanAsync(false);
                });
            });
        }

        private void OpenSelectedDirectory()
        {
            ModItem m = _allMods.Find(delegate(ModItem x) { return x.Key == _selectedModKey; });
            if (m != null && !string.IsNullOrEmpty(m.Directory) && Directory.Exists(m.Directory))
            {
                Process.Start(new ProcessStartInfo { FileName = m.Directory, UseShellExecute = true });
            }
        }

        // JSON Dictionary helpers (C# 5 safe)
        private static Dictionary<string, object> AsDict(Dictionary<string, object> parent, string key)
        {
            if (parent != null && parent.ContainsKey(key))
            {
                Dictionary<string, object> d = parent[key] as Dictionary<string, object>;
                if (d != null) return d;
            }
            return new Dictionary<string, object>();
        }

        private static List<Dictionary<string, object>> AsDictList(Dictionary<string, object> parent, string key)
        {
            List<Dictionary<string, object>> list = new List<Dictionary<string, object>>();
            if (parent != null && parent.ContainsKey(key))
            {
                IEnumerable seq = parent[key] as IEnumerable;
                if (seq != null)
                {
                    foreach (object item in seq)
                    {
                        Dictionary<string, object> d = item as Dictionary<string, object>;
                        if (d != null) list.Add(d);
                    }
                }
            }
            return list;
        }

        private static List<string> AsStrList(Dictionary<string, object> parent, string key)
        {
            List<string> list = new List<string>();
            if (parent != null && parent.ContainsKey(key))
            {
                IEnumerable seq = parent[key] as IEnumerable;
                if (seq != null)
                {
                    foreach (object item in seq)
                    {
                        if (item != null) list.Add(Convert.ToString(item));
                    }
                }
            }
            return list;
        }

        private static string Str(Dictionary<string, object> parent, string key, string fallback)
        {
            if (parent != null && parent.ContainsKey(key) && parent[key] != null)
                return Convert.ToString(parent[key]);
            return fallback;
        }

        private static bool Bool(Dictionary<string, object> parent, string key, bool fallback)
        {
            if (parent != null && parent.ContainsKey(key) && parent[key] != null)
                return Convert.ToBoolean(parent[key]);
            return fallback;
        }

        private static int IntVal(Dictionary<string, object> parent, string key, int fallback)
        {
            if (parent != null && parent.ContainsKey(key) && parent[key] != null)
                return Convert.ToInt32(parent[key]);
            return fallback;
        }
    }
}
