using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using Screen = System.Windows.Forms.Screen;

[assembly: AssemblyTitle("StudentManager")]
[assembly: AssemblyDescription("Offline student roster and grade analysis")]
[assembly: AssemblyVersion("1.0.0.0")]

namespace StudentManager
{
    // Honour the standard Windows "show without activation" launch request.
    // A person starting the EXE normally keeps regular mouse and keyboard focus.
    internal static class WindowActivation
    {
        [StructLayout(LayoutKind.Sequential)]
        private struct StartupInfo
        {
            public uint Size;
            public IntPtr Reserved, Desktop, Title;
            public uint X, Y, Width, Height, Columns, Rows, Fill, Flags;
            public ushort ShowWindow, ReservedSize;
            public IntPtr ReservedData, Input, Output, Error;
        }

        [DllImport("user32.dll")] private static extern int GetWindowLong(IntPtr window, int index);
        [DllImport("user32.dll")] private static extern int SetWindowLong(IntPtr window, int index, int value);
        [DllImport("kernel32.dll", EntryPoint = "GetStartupInfoW")]
        private static extern void GetStartupInfo(out StartupInfo info);

        public static bool Background = Requested();

        private static bool Requested()
        {
            const uint StartUseShowWindow = 1;
            const ushort ShowNoActivate = 4;
            StartupInfo info;
            GetStartupInfo(out info);
            return (info.Flags & StartUseShowWindow) != 0 && info.ShowWindow == ShowNoActivate;
        }

        public static void Configure(Window window)
        {
            if (!Background) return;
            window.ShowActivated = false;
            window.SourceInitialized += delegate
            {
                const int ExtendedStyle = -20, NoActivate = 0x08000000;
                var handle = new WindowInteropHelper(window).Handle;
                SetWindowLong(handle, ExtendedStyle, GetWindowLong(handle, ExtendedStyle) | NoActivate);
            };
            window.PreviewGotKeyboardFocus += delegate(object sender, System.Windows.Input.KeyboardFocusChangedEventArgs e)
            {
                if (!window.IsActive) e.Handled = true;
            };
        }
    }

    internal static class Program
    {
        [STAThread]
        public static int Main(string[] args)
        {
            var app = new Application { ShutdownMode = ShutdownMode.OnMainWindowClose };
            try
            {
                string directory;
                if (args.Length == 0)
                    directory = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                             "StudentManager.Course");
                else if (args.Length == 1 && args[0] == "--demo") directory = null;
                else if (args.Length == 2 && args[0] == "--data-dir" && Path.IsPathRooted(args[1]))
                    directory = Path.GetFullPath(args[1]);
                else throw new ArgumentException("请直接启动，或使用 --demo 或 --data-dir 加绝对路径。");

                using (var workspace = new Workspace(directory))
                {
                    app.Resources = (ResourceDictionary)Ui.Read("Theme.xaml");
                    var main = new MainView(workspace);
                    return app.Run(main.Window);
                }
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine(ex);
                if (args.Length == 0)
                    MessageBox.Show("无法启动 StudentManager。\n" + ex.GetBaseException().Message +
                                    "\n请保留原有数据，并检查目录权限或上次备份。", "StudentManager",
                                    MessageBoxButton.OK, MessageBoxImage.Warning);
                return 1;
            }
        }
    }

    internal static class Ui
    {
        // Only read packaged resources. Imported files are parsed strictly as text.
        internal static object Read(string name)
        {
            using (Stream source = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
            {
                if (source == null) throw new InvalidDataException("缺少界面资源 " + name);
                return XamlReader.Load(source);
            }
        }

        internal static Window Open(string name, Window owner = null)
        {
            var window = (Window)Read(name + ".xaml");
            if (owner != null) window.Owner = owner;
            // Screen.WorkingArea and WPF use different units on scaled desktops.
            // Query the current topology on each open, including after unplugging a display.
            var screen = owner == null
                ? Screen.AllScreens.FirstOrDefault(s => !s.Primary) ?? Screen.PrimaryScreen
                : Screen.FromHandle(new WindowInteropHelper(owner).Handle);
            var bounds = screen.WorkingArea;
            double scale = SystemParameters.PrimaryScreenWidth / Screen.PrimaryScreen.Bounds.Width;
            var area = new Rect(bounds.Left * scale, bounds.Top * scale, bounds.Width * scale, bounds.Height * scale);
            window.MaxHeight = Math.Max(460, area.Height - 12);
            window.MaxWidth = Math.Max(660, area.Width - 12);
            window.MinHeight = Math.Min(window.MinHeight, window.MaxHeight);
            window.MinWidth = Math.Min(window.MinWidth, window.MaxWidth);
            if (!Double.IsNaN(window.Width)) window.Width = Math.Min(window.Width, window.MaxWidth);
            if (!Double.IsNaN(window.Height)) window.Height = Math.Min(window.Height, window.MaxHeight);
            if (owner == null && !screen.Primary)
            {
                window.WindowStartupLocation = WindowStartupLocation.Manual;
                window.Left = area.Left + (area.Width - window.Width) / 2;
                window.Top = area.Top + (area.Height - window.Height) / 2;
                window.ShowActivated = false;
            }
            WindowActivation.Configure(window);
            return window;
        }

        internal static void Present(this Window dialog, string cancelId)
        {
            var owner = dialog.Owner;
            if (!WindowActivation.Background)
            {
                dialog.ShowDialog();
                return;
            }
            // ShowDialog activates the owner even if it is on another monitor.
            // An inactive window can still receive UI Automation commands. Keep
            // its form non-activating and disable the owner until the form closes.
            dialog.ShowActivated = false;
            var cancel = dialog.Btn(cancelId);
            cancel.IsCancel = false;
            cancel.Click += delegate { dialog.Close(); };
            dialog.PreviewKeyDown += delegate(object sender, System.Windows.Input.KeyEventArgs e)
            {
                if (e.Key == System.Windows.Input.Key.Escape) { e.Handled = true; dialog.Close(); }
            };
            dialog.Closed += delegate { owner.IsEnabled = true; };
            owner.IsEnabled = false;
            try { dialog.Show(); }
            catch { owner.IsEnabled = true; throw; }
        }

        internal static T Get<T>(this Window window, string key) where T : FrameworkElement
        {
            T widget = window.FindName(key) as T;
            if (widget == null) throw new InvalidOperationException("找不到控件 " + key);
            return widget;
        }

        internal static TextBlock Text(this Window window, string key) { return window.Get<TextBlock>(key); }
        internal static Button Btn(this Window window, string key) { return window.Get<Button>(key); }
        internal static ComboBox Combo(this Window window, string key) { return window.Get<ComboBox>(key); }
        internal static TextBox Box(this Window window, string key) { return window.Get<TextBox>(key); }

        internal static void Bar(Grid grid, int value, int total)
        {
            grid.ColumnDefinitions[0].Width = new GridLength(value, GridUnitType.Star);
            grid.ColumnDefinitions[1].Width = new GridLength(Math.Max(1, total) - value, GridUnitType.Star);
        }

        internal static Brush Color(string color)
        {
            var brush = (SolidColorBrush)new BrushConverter().ConvertFromInvariantString(color);
            brush.Freeze();
            return brush;
        }

        internal static void SetOptions(ComboBox field, string[] values, string choice = null)
        {
            field.ItemsSource = values;
            field.SelectedIndex = choice == null ? 0 : Array.IndexOf(values, choice);
        }

        internal static Visibility Show(bool condition)
        {
            return condition ? Visibility.Visible : Visibility.Collapsed;
        }

        internal static string Point(int? score) { return score.HasValue ? score.Value.ToString() : "—"; }
    }

    internal sealed class RowView
    {
        private static readonly string[] Fills = { "#DCF4EE", "#E6EDFF", "#F3E7FF", "#FFF0DD", "#FFE7EA" };
        private static readonly string[] Inks = { "#087768", "#335FB5", "#764DA2", "#9B5C18", "#AE4D5A" };
        public readonly Student Data;
        public RowView(Student student) { Data = student; }
        public string RowId { get { return "Student_" + Id; } }
        public string AccessibleName { get { return Id + " " + Name; } }
        public string Id { get { return Data.Id; } }
        public string Name { get { return Data.Name; } }
        public string Initial { get { return Name.Substring(0, 1); } }
        public string Group { get { return Data.Group; } }
        public string Chinese { get { return Ui.Point(Data.Chinese); } }
        public string Math { get { return Ui.Point(Data.Math); } }
        public string English { get { return Ui.Point(Data.English); } }
        public string Average { get { return Measures.Format(Data.Average); } }
        public string Status { get { return Data.Status; } }
        public Visibility StarVisibility { get { return Ui.Show(Data.Starred); } }
        private int Palette { get { return (int.Parse(Id.Substring(1)) + 4) % Fills.Length; } }
        public string AvatarBrush { get { return Fills[Palette]; } }
        public string AvatarInk { get { return Inks[Palette]; } }
        public string ChineseInk { get { return Mark(Data.Chinese); } }
        public string MathInk { get { return Mark(Data.Math); } }
        public string EnglishInk { get { return Mark(Data.English); } }
        private static string Mark(int? score) { return !score.HasValue ? "#8B9DA0" : score < 60 ? "#C64C39" : "#233D44"; }
        public string BadgeInk
        {
            get { return Data.Archived || !Data.Complete ? "#627782" : !Data.Passed ? "#AD4933" :
                         Data.Average >= 90 ? "#077362" : "#315EAA"; }
        }
        public string BadgeFill
        {
            get { return Data.Archived || !Data.Complete ? "#EDF1F3" : !Data.Passed ? "#FDECE7" :
                         Data.Average >= 90 ? "#DAF4E8" : "#E9F0FF"; }
        }
    }
}
