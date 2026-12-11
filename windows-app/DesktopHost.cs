using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace VideoDescriptor {
    public class DesktopHost : Form {
        [STAThread]
        public static int Main(string[] args) {
            try {
                string directory = args.Length > 0 ? args[0] : Path.GetDirectoryName(Path.GetDirectoryName(Application.ExecutablePath));
                string root = Path.GetDirectoryName(directory);
                string python = args.Length > 1 ? args[1] : Path.Combine(root, "python", "python.exe");
                if (!File.Exists(python)) python = Path.Combine(root, ".venv-windows", "Scripts", "python.exe");
                if (!File.Exists(python)) throw new Exception("Application Python runtime is missing. Reinstall the preview.");
                int testPort = 0;
                foreach (string argument in args) {
                    if (!argument.StartsWith("--ui-test-port=", StringComparison.Ordinal)) continue;
                    if (!Int32.TryParse(argument.Substring(15), out testPort) || testPort < 1024 || testPort > 65535)
                        throw new Exception("Invalid acceptance test port");
                    if (!File.Exists(Path.Combine(root, ".acceptance-installation.json")))
                        throw new Exception("UI acceptance requires a marked disposable test installation");
                }
                Run(python, directory, args.Length > 2 && args[2] == "--smoke", testPort);
                return 0;
            } catch (Exception ex) {
                if (args.Length > 2 && args[2] == "--smoke") {
                    File.WriteAllText(Path.Combine(args[0], "runtime", "desktop-smoke-error.txt"), ex.ToString());
                    return 1;
                }
                MessageBox.Show(ex.Message, "Video Descriptor не запустился", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }
        }
        readonly string python, directory;
        readonly WebView2 web = new WebView2();
        readonly TableLayoutPanel fallback = new TableLayoutPanel();
        readonly Label status = new Label();
        readonly Button retry = new Button();
        // Startup wait is shown as motion, not as a description of internals.
        readonly ProgressBar spinner = new ProgressBar();
        bool showingError;
        readonly NotifyIcon tray = new NotifyIcon();
        readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
        readonly HttpClient http = new HttpClient(new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false });
        readonly JavaScriptSerializer json = new JavaScriptSerializer();
        Dictionary<string, object> session;
        EventWaitHandle activate;
        bool busy, monitoring, quitting, initialized;
        string failure;
        readonly bool smoke;
        readonly int uiTestPort;
        bool smokeRunning;
        bool printingNotes;
        int pageGeneration;
        FileSystemWatcher jobWatcher;
        int jobsChanged;
        bool jobsActive, notifyCompletion;
        readonly long jobsSince = (long)(DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalMilliseconds;
        DesktopJob[] activeJobs = new DesktopJob[0];
        readonly Dictionary<string, double> outcomes = new Dictionary<string, double>();
        readonly Queue<DesktopJob> notifications = new Queue<DesktopJob>();
        DesktopJob balloon;
        DesktopJob lastFailure;
        ITaskbarList3 taskbar;
        static readonly int taskbarReady = RegisterWindowMessage("TaskbarButtonCreated");

        public sealed class DesktopJob {
            public string id { get; set; }
            public string status { get; set; }
            public string folder { get; set; }
            public string title { get; set; }
            public double created { get; set; }
            public double finished { get; set; }
            public StageProgress progress { get; set; }
        }

        public sealed class StageProgress {
            public double completed { get; set; }
            public double total { get; set; }
        }

        public enum TaskbarState { None = 0, Indeterminate = 1, Normal = 2, Error = 4 }

        public static DesktopJob SelectTaskbarJob(IEnumerable<DesktopJob> active, string job, string folder) {
            // A selected running recording wins. A queued recording must not hide a running one.
            return active.OrderBy(j => j.status != "running")
                .ThenBy(j => !(j.id == job || (!String.IsNullOrEmpty(folder) && j.folder == folder)))
                .ThenBy(j => j.created).ThenBy(j => j.id, StringComparer.Ordinal).FirstOrDefault();
        }

        public static TaskbarState ProgressState(DesktopJob job) {
            if (job == null || job.status == "done") return TaskbarState.None;
            if (job.status == "error") return TaskbarState.Error;
            var p = job.progress;
            return job.status == "running" && p != null && p.total > 0 && !Double.IsInfinity(p.total) &&
                p.completed >= 0 && p.completed <= p.total ? TaskbarState.Normal : TaskbarState.Indeterminate;
        }

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern int RegisterWindowMessage(string name);
        [DllImport("user32.dll")]
        static extern IntPtr GetForegroundWindow();

        [ComImport, Guid("56FDF344-FD6D-11d0-958A-006097C9A090")]
        class ShellTaskbar { }

        [ComImport, Guid("EA1AFB91-9E28-4B86-90E9-9E9F8A5EEA84"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface ITaskbarList3 {
            // Keep the ITaskbarList and ITaskbarList2 slots before the progress methods.
            void HrInit();
            void AddTab(IntPtr window);
            void DeleteTab(IntPtr window);
            void ActivateTab(IntPtr window);
            void SetActiveAlt(IntPtr window);
            void MarkFullscreenWindow(IntPtr window, [MarshalAs(UnmanagedType.Bool)] bool fullscreen);
            void SetProgressValue(IntPtr window, ulong completed, ulong total);
            void SetProgressState(IntPtr window, TaskbarState state);
        }

        protected override void WndProc(ref Message message) {
            base.WndProc(ref message);
            if (message.Msg != taskbarReady || taskbarReady == 0) return;
            ReleaseTaskbar();
            try {
                taskbar = (ITaskbarList3)new ShellTaskbar();
                taskbar.HrInit();
                UpdateTaskbar();
            } catch (COMException) { ReleaseTaskbar(); }
            catch (InvalidCastException) { ReleaseTaskbar(); }
        }

        void ReleaseTaskbar() {
            if (taskbar == null) return;
            Marshal.ReleaseComObject(taskbar);
            taskbar = null;
        }

        static string QueryValue(Uri uri, string key) {
            if (uri == null) return null;
            string prefix = key + "=";
            foreach (string field in uri.Query.TrimStart('?').Split('&'))
                if (field.StartsWith(prefix, StringComparison.Ordinal))
                    return Uri.UnescapeDataString(field.Substring(prefix.Length).Replace('+', ' '));
            return null;
        }

        void UpdateTaskbar() {
            if (taskbar == null || !IsHandleCreated) return;
            Uri source = initialized ? web.Source : null;
            var job = showingError ? null : SelectTaskbarJob(activeJobs, QueryValue(source, "job"),
                                                              QueryValue(source, "folder")) ?? lastFailure;
            TaskbarState state = ProgressState(job);
            try {
                taskbar.SetProgressState(Handle, state);
                if (state == TaskbarState.Normal) {
                    // SetProgressValue takes integers. Normalize only the stage's measured ratio.
                    const ulong units = 1000000;
                    taskbar.SetProgressValue(Handle, (ulong)(job.progress.completed / job.progress.total * units), units);
                } else if (state == TaskbarState.Error) {
                    taskbar.SetProgressValue(Handle, 1, 1); // Solid red is an error signal, not a percent.
                }
            } catch (COMException) { ReleaseTaskbar(); }
        }

        void WatchJobs() {
            if (jobWatcher != null) jobWatcher.Dispose();
            jobWatcher = new FileSystemWatcher(Path.Combine((string)session["workspace"], "output", "jobs"), "job.json");
            jobWatcher.IncludeSubdirectories = true;
            jobWatcher.NotifyFilter = NotifyFilters.FileName | NotifyFilters.LastWrite;
            FileSystemEventHandler changed = delegate { Interlocked.Exchange(ref jobsChanged, 1); };
            jobWatcher.Changed += changed;
            jobWatcher.Created += changed;
            jobWatcher.Deleted += changed;
            jobWatcher.Renamed += delegate { Interlocked.Exchange(ref jobsChanged, 1); };
            jobWatcher.Error += delegate { Interlocked.Exchange(ref jobsChanged, 1); };
            jobWatcher.EnableRaisingEvents = true;
            Interlocked.Exchange(ref jobsChanged, 1);
        }

        bool InForeground() { return IsHandleCreated && GetForegroundWindow() == Handle; }

        async Task PollJobs(Dictionary<string, object> expected) {
            if (jobWatcher == null || (Interlocked.Exchange(ref jobsChanged, 0) == 0 && !jobsActive)) return;
            try {
                string path = "/api/jobs?view=taskbar&since=" + jobsSince.ToString(System.Globalization.CultureInfo.InvariantCulture);
                using (var request = new HttpRequestMessage(HttpMethod.Get, (string)expected["url"] + path)) {
                    request.Headers.Add("X-App-Instance", (string)expected["instance"]);
                    using (var response = await http.SendAsync(request)) {
                        if (IsDisposed || busy || !Object.ReferenceEquals(expected, session)) return;
                        response.EnsureSuccessStatusCode();
                        var jobs = json.Deserialize<DesktopJob[]>(await response.Content.ReadAsStringAsync());
                        activeJobs = jobs.Where(j => j.status == "queued" || j.status == "running").ToArray();
                        jobsActive = activeJobs.Length > 0;
                        if (jobsActive) lastFailure = null;
                        foreach (var job in jobs.Where(j => j.status == "done" || j.status == "error")
                                                .OrderBy(j => j.finished)) {
                            double seen;
                            if (outcomes.TryGetValue(job.id, out seen) && seen >= job.finished) continue;
                            outcomes[job.id] = job.finished;
                            if (!jobsActive) lastFailure = job.status == "error" ? job : null;
                            if (!smoke && notifyCompletion && !InForeground()) notifications.Enqueue(job);
                        }
                        UpdateTaskbar();
                    }
                }
            } catch (HttpRequestException) {
                Interlocked.Exchange(ref jobsChanged, 1);
            } catch (TaskCanceledException) {
                Interlocked.Exchange(ref jobsChanged, 1);
            } catch (InvalidOperationException) {
                Interlocked.Exchange(ref jobsChanged, 1);
            } catch (ArgumentException) {
                Interlocked.Exchange(ref jobsChanged, 1);
            }
        }

        void ShowNextNotification() {
            if (!notifyCompletion || InForeground()) notifications.Clear();
            if (balloon != null || notifications.Count == 0) return;
            balloon = notifications.Dequeue();
            bool failed = balloon.status == "error";
            tray.ShowBalloonTip(8000, failed ? "Не удалось обработать запись" : "Обработка завершена",
                                String.IsNullOrWhiteSpace(balloon.title) ? "Запись" : balloon.title,
                                failed ? ToolTipIcon.Error : ToolTipIcon.Info);
        }

        async Task OpenNotifiedRecording() {
            var job = balloon;
            balloon = null;
            Restore();
            if (job == null || session == null || !initialized || showingError) return;
            string origin = (string)session["url"];
            try {
                if (!Allowed(web.CoreWebView2.Source, origin)) return;
                // Do not call Navigate: the shared shell must check report and quick-reply edits first.
                await web.CoreWebView2.ExecuteScriptAsync("if (location.origin === " + json.Serialize(origin) +
                    ") window.desktopOpenRecording?.(" + json.Serialize(job.id) + ");");
            } catch (InvalidOperationException) { } catch (COMException) { }
        }

        const string SetupSmokeCheck = @"(() => {
            const missing = ['setup-wizard','download-consent','probe-model','gemini-form','setup-finish']
                .filter(id => !document.getElementById(id));
            for (const [id, handler] of [['probe-model','onclick'],['gemini-form','onsubmit'],['setup-finish','onclick']]) {
                if (typeof document.getElementById(id)?.[handler] !== 'function') missing.push(id + '.' + handler);
            }
            const link = document.getElementById('setup-open');
            // In-app destinations are buttons with data-href; an anchor keeps href.
            const route = link?.dataset?.href || link?.getAttribute?.('href');
            const target = route ? new URL(route, location.href) : null;
            if (link?.dataset.desktopCommand !== 'settings' || !target || target.origin !== location.origin ||
                target.pathname !== '/' || target.search || target.hash !== '#settings') missing.push('setup-open route');
            return missing;
        })()";

        async Task RequireSetupUI(CoreWebView2 core) {
            string missing = "";
            // The shared shell resolves /health asynchronously before mounting Windows routes.
            for (int attempt = 0; attempt < 100; attempt++) {
                missing = await core.ExecuteScriptAsync(SetupSmokeCheck);
                if (missing == "[]") return;
                await Task.Delay(100);
            }
            throw new Exception("AI setup DOM or handlers missing: " + missing);
        }

        public DesktopHost(string py, string dir, bool test, int testPort) {
            python = py; directory = dir; smoke = test; uiTestPort = testPort;
            Text = "Video Descriptor"; Size = new Size(1200, 820); MinimumSize = new Size(760, 560);
            StartPosition = FormStartPosition.CenterScreen;
            Icon = new Icon(Path.Combine(dir, "app.ico"));
            http.Timeout = TimeSpan.FromSeconds(2);
            // The web interface owns the whole client area; native controls exist only in the fallback.
            fallback.Dock = DockStyle.Fill; fallback.Visible = false;
            fallback.ColumnCount = 1; fallback.RowCount = 3;
            fallback.BackColor = Color.FromArgb(245, 246, 246);
            fallback.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100F));
            fallback.RowStyles.Add(new RowStyle(SizeType.Percent, 100F));
            fallback.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            fallback.RowStyles.Add(new RowStyle(SizeType.AutoSize));
            status.Dock = DockStyle.Fill; status.TextAlign = ContentAlignment.MiddleCenter;
            status.Font = new Font("Segoe UI", 11);
            status.ForeColor = Color.FromArgb(31, 37, 35);
            status.Text = "Запуск Video Descriptor…";
            retry.Text = "Попробовать снова"; retry.AutoSize = true;
            retry.Anchor = AnchorStyles.None; retry.Margin = new Padding(0, 12, 0, 12);
            retry.Click += async delegate { await Connect(); };
            fallback.Controls.Add(status, 0, 0);
            fallback.Controls.Add(retry, 0, 1);
            spinner.Style = ProgressBarStyle.Marquee; spinner.MarqueeAnimationSpeed = 30;
            spinner.Width = 240; spinner.Height = 6; spinner.Anchor = AnchorStyles.None;
            spinner.Margin = new Padding(0, 0, 0, 48); spinner.Visible = false;
            fallback.Controls.Add(spinner, 0, 2);
            web.Dock = DockStyle.Fill; web.Visible = false;
            Controls.Add(web); Controls.Add(fallback);
            tray.Icon = Icon; tray.Text = "Video Descriptor"; tray.Visible = true;
            var menu = new ContextMenuStrip();
            menu.Items.Add("Открыть", null, delegate { Restore(); });
            menu.Items.Add("Завершить приложение", null, async delegate { await Quit(); });
            tray.ContextMenuStrip = menu; tray.DoubleClick += delegate { Restore(); };
            tray.BalloonTipClosed += delegate { balloon = null; };
            tray.BalloonTipClicked += async delegate { await OpenNotifiedRecording(); };
            FormClosing += delegate(object sender, FormClosingEventArgs e) {
                if (!quitting && e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; Hide(); }
            };
            Shown += async delegate { await Connect(); };
            timer.Interval = 2500;
            timer.Tick += async delegate {
                if (activate != null && activate.WaitOne(0)) Restore();
                if (busy || monitoring || session == null) return;
                monitoring = true;
                var checkedSession = session;
                try {
                    try { await Health(); }
                    catch (Exception ex) {
                        if (!busy && !IsDisposed && Object.ReferenceEquals(session, checkedSession))
                            ShowError("Связь с Video Descriptor прервалась. Нажмите «Попробовать снова».\n" + ex.Message);
                        return;
                    }
                    if (!busy && !IsDisposed && !showingError && Object.ReferenceEquals(session, checkedSession)) {
                        await PollJobs(checkedSession);
                        if (!busy && !IsDisposed && !showingError) ShowNextNotification();
                    }
                } finally { monitoring = false; }
            };
            timer.Start();
        }

        void Restore() { Show(); WindowState = FormWindowState.Normal; Activate(); }
        void RequireClientArea() {
            // The web interface owns the whole client area; no native toolbar may occupy it.
            if (web.Dock != DockStyle.Fill) throw new Exception("WebView is not docked to the client area");
            foreach (Control child in Controls)
                if (child != web && child.Visible)
                    throw new Exception("Native chrome still occupies the client area");
            PerformLayout();
            Rectangle client = ClientRectangle;
            if (web.Bounds.X != 0 || web.Bounds.Y != 0 ||
                Math.Abs(web.Bounds.Width - client.Width) > 2 || Math.Abs(web.Bounds.Height - client.Height) > 2)
                throw new Exception("WebView does not fill the client area");
        }
        void ShowError(string text) {
            web.Visible = false;
            status.Text = text +
                "\n\nЖурналы: " + Path.Combine(directory, "runtime", "logs") +
                "\nЕсли закрыть окно, приложение останется в трее.";
            fallback.Visible = true; status.Visible = true;
            showingError = true; spinner.Visible = false; retry.Visible = true;
            retry.Enabled = true;
            UpdateTaskbar();
        }
        public static bool Allowed(string address, string origin) {
            Uri target, expected;
            return Uri.TryCreate(address, UriKind.Absolute, out target) &&
                Uri.TryCreate(origin, UriKind.Absolute, out expected) &&
                target.Scheme == "http" && target.Host == "127.0.0.1" &&
                target.Port == expected.Port && target.UserInfo == "";
        }
        async Task Health() {
            var expected = session;
            string body = await http.GetStringAsync((string)expected["url"] + "/health");
            var info = json.Deserialize<Dictionary<string, object>>(body);
            foreach (string key in new [] { "instance", "workspace", "installation" })
                if (!info.ContainsKey(key) || !Object.Equals(info[key], expected[key]))
                    throw new Exception("На порту другой экземпляр приложения.");
            if ((string)info["app"] != "video-descriptor-windows" || Convert.ToInt32(info["desktop_protocol"]) != 1)
                throw new Exception("На этом порту отвечает другое приложение.");
            object enabled;
            if (Object.ReferenceEquals(session, expected))
                notifyCompletion = !info.TryGetValue("notify_completion", out enabled) || !Object.Equals(enabled, false);
        }
        async Task RecordPdf(Dictionary<string, object> owner, string operation, string outcome) {
            try {
                using (var request = new HttpRequestMessage(HttpMethod.Post, (string)owner["url"] + "/api/native/notes-pdf")) {
                    request.Headers.Add("X-App-Instance", (string)owner["instance"]);
                    request.Content = new StringContent(json.Serialize(new { operation, outcome }), Encoding.UTF8, "application/json");
                    using (await http.SendAsync(request)) { }
                }
            } catch (HttpRequestException) { }
            catch (OperationCanceledException) { }
        }
        async Task PrintNotes(CoreWebView2 core, CoreWebView2Environment env, CoreWebView2WebMessageReceivedEventArgs message) {
            var owner = session;
            if (!Allowed(message.Source, (string)owner["url"]) || message.Source != core.Source ||
                new Uri(message.Source).AbsolutePath != "/create" || message.WebMessageAsJson != "\"notes-pdf\"") return;
            if (printingNotes) { core.PostWebMessageAsString("notes-pdf:error"); return; }
            printingNotes = true;
            int generation = pageGeneration;
            string operation = Guid.NewGuid().ToString("N"), outcome = "error";
            var started = RecordPdf(owner, operation, "running");
            try {
                outcome = await SaveNotesPdf(core, env, generation);
            } catch (Exception) {
                // Paths and document text are never sent to the backend or shown in the error.
            }
            try {
                if (pageGeneration == generation) {
                    await core.ExecuteScriptAsync("document.querySelector('body > .notes-print')?.remove()");
                    if (pageGeneration == generation) core.PostWebMessageAsString("notes-pdf:" + outcome);
                }
            } catch (Exception) { /* The WebView may already have closed. */ }
            finally { printingNotes = false; }
            await started;
            await RecordPdf(owner, operation, outcome);
        }
        async Task<string> SaveNotesPdf(CoreWebView2 core, CoreWebView2Environment env, int generation) {
            const string snapshot = "document.querySelector('body > .notes-print')?.dataset.title ?? null";
            string title = json.Deserialize<string>(await core.ExecuteScriptAsync(snapshot));
            if (title == null || pageGeneration != generation) return "error";
            foreach (char invalid in Path.GetInvalidFileNameChars()) title = title.Replace(invalid, '_');
            title = title.Substring(0, Math.Min(120, title.Length)).Trim(' ', '.');
            if (title.Length > 0 && Char.IsHighSurrogate(title[title.Length - 1])) title = title.Substring(0, title.Length - 1);
            using (var dialog = new SaveFileDialog { Filter = "PDF (*.pdf)|*.pdf", DefaultExt = "pdf",
                AddExtension = true, FileName = "Запись.pdf", Title = "Сохранить PDF" }) {
                if (title.Length > 0) {
                    string stem = title.Split('.')[0].ToUpperInvariant();
                    if (new [] { "CON", "PRN", "AUX", "NUL" }.Contains(stem) ||
                        (stem.Length == 4 && (stem.StartsWith("COM") || stem.StartsWith("LPT")) && "123456789¹²³".Contains(stem[3])))
                        title = "_" + title;
                    dialog.FileName = title + ".pdf";
                }
                if (dialog.ShowDialog(this) != DialogResult.OK) return "cancelled";
                if (pageGeneration != generation || await core.ExecuteScriptAsync(snapshot) == "null" || pageGeneration != generation) return "error";
                var settings = env.CreatePrintSettings();
                settings.ShouldPrintHeaderAndFooter = false;
                return await core.PrintToPdfAsync(dialog.FileName, settings) ? "done" : "error";
            }
        }
        async Task Connect() {
            if (busy) return;
            busy = true; retry.Enabled = false;
            web.Visible = false; fallback.Visible = true; status.Visible = true;
            status.Text = "Запускаем Video Descriptor…";
            showingError = false; retry.Visible = false; spinner.Visible = true;
            try {
                string output = await Task.Run(() => {
                    var start = new ProcessStartInfo(python, "-X utf8 \"" + Path.Combine(directory, "desktop.py") + "\"");
                    start.UseShellExecute = false; start.CreateNoWindow = true;
                    start.RedirectStandardOutput = true; start.RedirectStandardError = true;
                    start.StandardOutputEncoding = Encoding.UTF8; start.StandardErrorEncoding = Encoding.UTF8;
                    start.WorkingDirectory = Path.GetDirectoryName(directory);
                    using (var process = Process.Start(start)) {
                        string stdout = process.StandardOutput.ReadToEnd();
                        string stderr = process.StandardError.ReadToEnd();
                        process.WaitForExit();
                        if (process.ExitCode != 0) throw new Exception(stderr);
                        return stdout;
                    }
                });
                session = json.Deserialize<Dictionary<string, object>>(output);
                await Health();
                WatchJobs();
                if (!initialized) {
                    string fixedRuntime = Path.Combine(directory, "webview2-runtime");
                    if (!File.Exists(Path.Combine(fixedRuntime, "msedgewebview2.exe"))) fixedRuntime = null;
                    var options = new CoreWebView2EnvironmentOptions();
                    if (uiTestPort > 0) options.AdditionalBrowserArguments =
                        "--remote-debugging-address=127.0.0.1 --remote-debugging-port=" + uiTestPort;
                    var env = await CoreWebView2Environment.CreateAsync(fixedRuntime, Path.Combine(directory, "runtime", "webview"), options);
                    await web.EnsureCoreWebView2Async(env);
                    var core = web.CoreWebView2;
                    core.Settings.AreHostObjectsAllowed = false;
                    core.Settings.IsWebMessageEnabled = true;
                    core.WebMessageReceived += async delegate(object s, CoreWebView2WebMessageReceivedEventArgs e) {
                        await PrintNotes(core, env, e);
                    };
                    core.Settings.AreDevToolsEnabled = false;
                    core.Settings.AreBrowserAcceleratorKeysEnabled = false;
                    core.Settings.AreDefaultContextMenusEnabled = false;
                    core.SourceChanged += delegate { UpdateTaskbar(); };
                    core.PermissionRequested += delegate(object s, CoreWebView2PermissionRequestedEventArgs e) { e.State = CoreWebView2PermissionState.Deny; };
                    core.ProcessFailed += delegate { ShowError("Окно приложения перестало отвечать. Закройте Video Descriptor через значок в трее и откройте снова — начатая обработка продолжится."); };
                    core.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e) {
                        e.Cancel = !Allowed(e.Uri, (string)session["url"]);
                        if (!e.Cancel) ++pageGeneration;
                    };
                    core.FrameNavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs e) { e.Cancel = !Allowed(e.Uri, (string)session["url"]); };
                    core.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs e) {
                        e.Handled = true;
                        if (Allowed(e.Uri, (string)session["url"])) core.Navigate(e.Uri);
                    };
                    core.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
                    core.WebResourceRequested += delegate(object s, CoreWebView2WebResourceRequestedEventArgs e) {
                        if (!Allowed(e.Request.Uri, (string)session["url"]))
                            e.Response = env.CreateWebResourceResponse(new MemoryStream(), 403, "Blocked", "Content-Type: text/plain");
                    };
                    core.NavigationCompleted += async delegate(object s, CoreWebView2NavigationCompletedEventArgs e) {
                        if (!e.IsSuccess) { ShowError("Не удалось открыть окно приложения (" + e.WebErrorStatus + ")."); return; }
                        if (smoke && !smokeRunning) {
                            smokeRunning = true;
                            try {
                                RequireClientArea();
                                string content = await core.ExecuteScriptAsync("document.body.innerText");
                                if (content.Length < 80) throw new Exception("UI document is empty");
                                await RequireSetupUI(core);
                                string job = Path.Combine((string)session["workspace"], "output", "jobs", "desktop-smoke", "job.json");
                                Directory.CreateDirectory(Path.GetDirectoryName(job));
                                File.WriteAllText(job, "{\"status\":\"running\"}");
                                try {
                                    var stop = new HttpRequestMessage(HttpMethod.Post, (string)session["url"] + "/api/native/stop");
                                    stop.Headers.Add("X-App-Instance", (string)session["instance"]);
                                    stop.Content = new ByteArrayContent(new byte[0]);
                                    if ((await http.SendAsync(stop)).StatusCode != HttpStatusCode.Conflict)
                                        throw new Exception("Active queue was not protected");
                                    Close();
                                    if (Visible || IsDisposed) throw new Exception("Close did not hide to tray");
                                    await Health();
                                    var repeat = new ProcessStartInfo(Application.ExecutablePath,
                                        "\"" + directory + "\" \"" + python + "\"") { UseShellExecute = false };
                                    using (var second = Process.Start(repeat)) {
                                        bool exited = await Task.Run(() => second.WaitForExit(10000));
                                        if (!exited || second.ExitCode != 0) throw new Exception("Second window was not suppressed");
                                    }
                                    await Task.Delay(3000);
                                    if (!Visible) throw new Exception("Repeated launch did not restore window");
                                } finally { File.Delete(job); }
                                var shutdown = new HttpRequestMessage(HttpMethod.Post, (string)session["url"] + "/api/native/stop");
                                shutdown.Headers.Add("X-App-Instance", (string)session["instance"]);
                                shutdown.Content = new ByteArrayContent(new byte[0]);
                                (await http.SendAsync(shutdown)).EnsureSuccessStatusCode();
                                await Task.Delay(6000);
                                if (!status.Visible || !showingError)
                                    throw new Exception("Backend loss did not show an error screen");
                                if (!retry.Visible || !retry.Enabled)
                                    throw new Exception("Error screen did not offer a native retry");
                                await Connect();
                                if (!web.Visible || status.Visible || fallback.Visible)
                                    throw new Exception("Retry did not restore WebView");
                                await Health();
                            } catch (Exception ex) { failure = ex.ToString(); }
                            finally { quitting = true; Close(); }
                        }
                    };
                    initialized = true;
                }
                web.Visible = true; status.Visible = false; fallback.Visible = false;
                web.CoreWebView2.Navigate((string)session["url"]);
            } catch (Exception ex) {
                ShowError(ex.Message + "\nДля окна нужен Microsoft Edge WebView2 Runtime.");
                if (smoke) { failure = ex.ToString(); quitting = true; Close(); }
            } finally { busy = false; retry.Enabled = true; }
        }
        async Task Quit() {
            if (busy) return;
            busy = true;
            try {
                if (session != null) {
                    await Health();
                    var request = new HttpRequestMessage(HttpMethod.Post, (string)session["url"] + "/api/native/stop");
                    request.Headers.Add("X-App-Instance", (string)session["instance"]);
                    request.Content = new ByteArrayContent(new byte[0]);
                    var response = await http.SendAsync(request);
                    if (response.StatusCode == HttpStatusCode.Conflict) {
                        MessageBox.Show("Запись ещё обрабатывается. Дождитесь окончания — а окно можно пока закрыть, приложение останется в трее.", Text);
                        return;
                    }
                    response.EnsureSuccessStatusCode();
                }
                quitting = true; Close();
            } catch (Exception ex) {
                // Closing only the shell is always safe: no process termination, even after a crash.
                if (MessageBox.Show("Video Descriptor не отвечает (" + ex.Message + ").\nЗакрыть только окно и значок в трее? Начатая обработка продолжится.", Text,
                    MessageBoxButtons.YesNo) == DialogResult.Yes) { quitting = true; Close(); }
            } finally { busy = false; }
        }
        protected override void Dispose(bool disposing) {
            if (disposing) {
                if (jobWatcher != null) jobWatcher.Dispose();
                ReleaseTaskbar();
                timer.Dispose(); tray.Dispose(); http.Dispose(); web.Dispose();
            }
            base.Dispose(disposing);
        }
        public static void Verify() {
            string root = "http://127.0.0.1:8780";
            if (!Allowed(root + "/create", root) || Allowed("https://example.org", root) ||
                Allowed("http://127.0.0.1:8000", root) || Allowed("file:///C:/Windows", root) ||
                Allowed("http://127.0.0.1.evil.org:8780", root) || Allowed("http://user@127.0.0.1:8780", root))
                throw new Exception("Navigation policy failed");
        }
        public static void Run(string python, string directory) { Run(python, directory, false); }
        public static void Run(string python, string directory, bool smoke, int testPort = 0) {
            Application.EnableVisualStyles();
            string key;
            using (var hash = SHA256.Create()) key = BitConverter.ToString(hash.ComputeHash(Encoding.UTF8.GetBytes(directory.ToLowerInvariant()))).Replace("-", "");
            using (var mutex = new Mutex(false, "Local\\VideoDescriptor-" + key))
            using (var signal = new EventWaitHandle(false, EventResetMode.AutoReset, "Local\\VideoDescriptorShow-" + key)) {
                bool owned;
                try { owned = mutex.WaitOne(0); } catch (AbandonedMutexException) { owned = true; }
                if (!owned) { signal.Set(); return; }
                try {
                    using (var window = new DesktopHost(python, directory, smoke, testPort)) {
                        window.activate = signal;
                        Application.Run(window);
                        if (window.failure != null) throw new Exception(window.failure);
                    }
                } finally { mutex.ReleaseMutex(); }
            }
        }
    }
}
