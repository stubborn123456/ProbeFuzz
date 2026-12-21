using System;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;

namespace StudentManager
{
    internal sealed partial class MainView
    {
        private bool compact;

        private void ConfigureWindow()
        {
            w.Resources["RosterRowHeight"] = 56.0;
            w.AllowDrop = true;
            w.PreviewDragEnter += FileDrag;
            w.PreviewDragOver += FileDrag;
            w.PreviewDrop += delegate(object sender, DragEventArgs args)
            {
                if (!args.Data.GetDataPresent(DataFormats.FileDrop)) return;
                args.Handled = true;
                string path = DroppedCsv(args);
                if (path == null) Notify("请拖入一个本地 CSV 文件。", true);
                else Transfer(path);
            };
            w.SizeChanged += delegate { AdjustLayout(); };
            list.SizeChanged += delegate
            {
                if (list.ActualHeight < 1) return;
                // Keep page boundaries stable while fitting six complete records on a short display.
                double height = Math.Max(39, Math.Min(72, Math.Floor((list.ActualHeight - 3) / PageSize)));
                if (height != (double)w.Resources["RosterRowHeight"]) w.Resources["RosterRowHeight"] = height;
            };
            list.PreviewMouseRightButtonDown += delegate(object sender, MouseButtonEventArgs args)
            {
                var item = ItemsControl.ContainerFromElement(list, args.OriginalSource as DependencyObject) as ListBoxItem;
                if (item == null) return;
                item.IsSelected = true;
                item.Focus();
            };
            list.ContextMenuOpening += delegate(object sender, ContextMenuEventArgs e)
            {
                var row = Selected;
                if (row == null || (e.CursorLeft >= 0 &&
                    !(ItemsControl.ContainerFromElement(list, e.OriginalSource as DependencyObject) is ListBoxItem)))
                {
                    e.Handled = true;
                    return;
                }
                var menu = list.ContextMenu;
                menu.Items.Clear();
                menu.Items.Add(new MenuItem { Header = row.Name + "  ·  " + row.Id, IsEnabled = false });
                menu.Items.Add(new Separator());
                if (!row.Archived)
                {
                    AddAction(menu, "编辑资料和成绩", EditSelected, "F2");
                    AddAction(menu, row.Starred ? "取消标星" : "标星", ToggleStar);
                }
                AddAction(menu, "查看所在班级分析", () =>
                {
                    analysisGroup.SelectedItem = row.Group;
                    subject.SelectedIndex = 0;
                    Navigate("Analysis");
                });
                AddAction(menu, row.Archived ? "恢复到名册" : "归档学生", Archive);
            };
        }

        private static string DroppedCsv(DragEventArgs args)
        {
            var files = args.Data.GetData(DataFormats.FileDrop) as string[];
            if (files == null || files.Length != 1 ||
                !String.Equals(Path.GetExtension(files[0]), ".csv", StringComparison.OrdinalIgnoreCase)) return null;
            return files[0];
        }

        private static void FileDrag(object sender, DragEventArgs args)
        {
            if (!args.Data.GetDataPresent(DataFormats.FileDrop)) return;
            args.Effects = DroppedCsv(args) == null ? DragDropEffects.None : DragDropEffects.Copy;
            args.Handled = true;
        }

        private static void AddAction(ContextMenu menu, string title, Action command, string key = "")
        {
            var item = new MenuItem { Header = title, InputGestureText = key };
            item.Click += delegate { command(); };
            menu.Items.Add(item);
        }

        private void AdjustLayout()
        {
            bool small = w.ActualHeight < 793;
            if (small == compact) return;
            compact = small;
            var rows = w.Get<Grid>("ShellGrid").RowDefinitions;
            rows[0].Height = new GridLength(small ? 54 : 68);
            rows[2].Height = new GridLength(small ? 27 : 38);
            w.Get<Grid>("WorkspaceArea").Margin = small ? new Thickness(17, 9, 17, 0) : new Thickness(25, 18, 25, 0);
            w.Get<DockPanel>("PageHeader").Margin = new Thickness(0, 0, 0, small ? 8 : 15);
            w.Text("PageTitle").FontSize = small ? 21 : 25;
            var cards = w.Get<UniformGrid>("Overview");
            cards.Margin = new Thickness(0, 0, 0, small ? 9 : 16);
            foreach (Border card in cards.Children.OfType<Border>())
                card.Padding = new Thickness(17, small ? 5 : 12, 17, small ? 5 : 12);
            foreach (var key in new[] { "ResultCount", "RosterMean", "PassRate", "ConcernCount" })
            {
                w.Text(key).FontSize = small ? 23 : 29;
                w.Text(key + "Hint").Visibility = Ui.Show(!small);
            }
            w.Get<Grid>("FilterPanel").Margin = small ? new Thickness(15, 8, 15, 7) : new Thickness(15, 15, 15, 13);
            var panel = w.Get<Grid>("ListPanel").RowDefinitions;
            panel[1].Height = new GridLength(small ? 29 : 35);
            panel[3].Height = new GridLength(small ? 39 : 48);
            w.Get<Grid>("Identity").Margin = small ? new Thickness(0, 6, 0, 9) : new Thickness(0, 15, 0, 17);
            w.Get<Border>("ProfileRule").Margin = small ? new Thickness(0, 10, 0, 7) : new Thickness(0, 18, 0, 13);
            w.Btn("EditStudent").Content = small ? "编辑资料" : "编辑资料和成绩";
            LayoutActions();
        }

        private void LayoutActions()
        {
            var actions = w.Get<UniformGrid>("ProfileActions");
            actions.Columns = compact && Selected != null && !Selected.Archived ? 2 : 1;
        }
    }
}
