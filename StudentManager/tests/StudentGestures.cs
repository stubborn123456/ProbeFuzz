using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Threading;
using StudentManager;

// Exercise WPF event handlers in a separate test executable. This does not send
// desktop input or extend the platform's supported UI Automation operations.
internal static class StudentGestures
{
    private static Window owner;
    private static Exception failure;
    private static int count;

    private static void Check(bool ok, string description)
    {
        if (!ok) throw new Exception(description);
        Console.WriteLine("Pass " + (++count) + ": " + description);
    }

    private static void Click(Button button)
    {
        button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent, button));
    }

    private static void WithDialog(Action launch, string title, Action<Window> verify)
    {
        bool seen = false;
        // Active windows use a modal loop. Background forms return immediately.
        // In either case, exercise the form once the controls have loaded.
        owner.Dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, new Action(delegate
        {
            var dialog = owner.OwnedWindows.OfType<Window>().FirstOrDefault(x => x.IsVisible);
            try
            {
                if (dialog == null) return;
                seen = true;
                Check(dialog.Title == title, "opened " + title);
                verify(dialog);
            }
            catch (Exception ex) { failure = ex; }
            finally { if (dialog != null && dialog.IsVisible) dialog.Close(); }
        }));
        launch();
        if (!seen) owner.Dispatcher.Invoke(DispatcherPriority.SystemIdle, new Action(delegate { }));
        if (failure != null) throw failure;
        if (!seen) throw new Exception("No modal dialog for " + title);
    }

    private static DragEventArgs Drag(RoutedEvent routed, params string[] files)
    {
        // WPF does not expose a public DragEventArgs constructor in .NET Framework.
        // Create a synthetic file payload solely in this test process.
        var data = new DataObject(DataFormats.FileDrop, files);
        var args = (DragEventArgs)Activator.CreateInstance(typeof(DragEventArgs),
            BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public, null,
            new object[] { data, DragDropKeyStates.None, DragDropEffects.Copy, owner, new Point(30, 30) }, null);
        args.RoutedEvent = routed;
        owner.RaiseEvent(args);
        return args;
    }

    private static void TestRoster()
    {
        Check(owner.Text("ResultCount").Text == "12" && owner.Text("ModeLabel").Text == "演示模式",
              "demo starts with 12 students");
        var list = owner.Get<ListBox>("StudentList");
        list.UpdateLayout();
        var third = (ListBoxItem)list.ItemContainerGenerator.ContainerFromIndex(2);
        var click = new MouseButtonEventArgs(Mouse.PrimaryDevice, Environment.TickCount, MouseButton.Right)
            { RoutedEvent = UIElement.PreviewMouseRightButtonDownEvent, Source = third };
        list.RaiseEvent(click);
        Check(third.IsSelected && owner.Text("DetailName").Text == "周可欣", "right-click selects the actual row");
        WithDialog(delegate
        {
            var dbl = new MouseButtonEventArgs(Mouse.PrimaryDevice, Environment.TickCount, MouseButton.Left)
                { RoutedEvent = Control.MouseDoubleClickEvent, Source = third };
            list.RaiseEvent(dbl);
        }, "编辑学生", d =>
        {
            Check(d.Box("StudentName").Text == "周可欣" && d.Box("StudentId").Text == "S1003",
                  "double-click edits selected student");
            d.Box("StudentName").Text = "演示名称";
            d.Close();
        });
        Check(owner.Text("DetailName").Text == "周可欣", "closing without save discards edits");
    }

    private static void TestDrop(string csv)
    {
        Check(Drag(DragDrop.PreviewDragEnterEvent, csv).Effects == DragDropEffects.Copy, "CSV drag enter offers Copy");
        Check(Drag(DragDrop.PreviewDragOverEvent, csv, csv).Effects == DragDropEffects.None, "multiple files rejected");
        Check(Drag(DragDrop.PreviewDragOverEvent, Path.ChangeExtension(csv, ".txt")).Effects == DragDropEffects.None,
              "non-CSV rejected");
        Drag(DragDrop.PreviewDropEvent, csv, csv);
        Check(owner.Text("Message").Text == "请拖入一个本地 CSV 文件。", "rejected drop gives feedback");
        WithDialog(delegate { Drag(DragDrop.PreviewDropEvent, csv); }, "数据工具", d =>
        {
            var import = d.Btn("ImportCsv");
            var text = d.Box("ImportText");
            Check(text.Text.Contains("T2001") && text.Text.Contains("T2002") && !import.IsEnabled,
                  "file drop populates preview without committing");
            Click(d.Btn("CheckImport"));
            Check(import.IsEnabled && d.Text("ImportStatus").Text.Contains("2 名学生"), "two rows validated");
            text.Text += "\r\n";
            Check(!import.IsEnabled, "editing invalidates confirmation");
            Click(d.Btn("CheckImport"));
            Click(import);
        });
        Check(owner.Text("ResultCount").Text == "14", "batch committed once");
        Click(owner.Btn("Undo"));
        Check(owner.Text("ResultCount").Text == "12", "single undo restores original list");
    }

    [STAThread]
    public static int Main(string[] args)
    {
        WindowActivation.Background = true;
        var app = new Application { ShutdownMode = ShutdownMode.OnMainWindowClose };
        using (var workspace = new Workspace(null))
        {
            app.Resources = (ResourceDictionary)Ui.Read("Theme.xaml");
            owner = new MainView(workspace).Window;
            owner.Dispatcher.BeginInvoke(DispatcherPriority.ApplicationIdle, new Action(delegate
            {
                try { TestRoster(); TestDrop(args[0]); }
                catch (Exception ex) { failure = ex; }
                finally { owner.Close(); }
            }));
            app.Run(owner);
        }
        if (failure != null) { Console.Error.WriteLine(failure); return 1; }
        Console.WriteLine("WPF event checks passed: " + count);
        return 0;
    }
}
