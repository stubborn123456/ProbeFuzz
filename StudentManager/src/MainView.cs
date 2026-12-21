using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace StudentManager
{
    internal sealed partial class MainView
    {
        private const int PageSize = 6;
        private readonly Roster data;
        private readonly ListBox list;
        private readonly Window w;
        private readonly TextBox search;
        private readonly ComboBox groups, states, sort, analysisGroup, subject;
        private readonly string[] pages = { "Roster", "Analysis", "History" };
        private List<Student> matches;
        private int page;
        private bool refreshing;
        private string visible = "Roster";
        public Window Window { get { return w; } }
        private Student Selected
        {
            get { var view = list.SelectedItem as RowView; return view == null ? null : view.Data; }
        }

        public MainView(Workspace workspace)
        {
            w = Ui.Open("Main");
            data = workspace.Data;
            search = w.Box("SearchBox");
            groups = w.Combo("ClassFilter");
            states = w.Combo("StatusFilter");
            sort = w.Combo("SortBy");
            list = w.Get<ListBox>("StudentList");
            analysisGroup = w.Combo("AnalysisClass");
            subject = w.Combo("AnalysisSubject");
            var allClasses = new[] { "全部班级" }.Concat(Student.Groups).ToArray();
            Ui.SetOptions(groups, allClasses);
            Ui.SetOptions(states, new[] { "全部状态", "优秀", "全部及格", "需关注", "待录入", "已标星", "已归档" });
            Ui.SetOptions(sort, new[] { "学号升序", "均分从高到低", "均分从低到高", "姓名顺序" });
            Ui.SetOptions(analysisGroup, allClasses);
            Ui.SetOptions(subject, Student.Subjects);
            foreach (string name in pages)
            {
                string target = name;
                w.Btn("Nav" + target).Click += delegate { Navigate(target); };
            }
            w.Btn("NewStudent").Click += delegate { Edit(null); };
            w.Btn("EditStudent").Click += delegate { EditSelected(); };
            w.Btn("ToggleStar").Click += delegate { ToggleStar(); };
            w.Btn("ArchiveStudent").Click += delegate { Archive(); };
            w.Btn("PrevPage").Click += delegate { TurnPage(-1); };
            w.Btn("NextPage").Click += delegate { TurnPage(1); };
            w.Btn("ClearSearch").Click += delegate { search.Clear(); search.Focus(); };
            w.Btn("ResetFilters").Click += delegate { Reset(); };
            w.Btn("OpenTransfer").Click += delegate { Transfer(); };
            w.Btn("Undo").Click += delegate { MoveHistory(true); };
            w.Btn("Redo").Click += delegate { MoveHistory(false); };
            w.Btn("ShowRoster").Click += delegate { Reset(null, (string)analysisGroup.SelectedItem); Navigate("Roster"); };
            list.SelectionChanged += delegate { if (!refreshing) RefreshDetails(); };
            list.MouseDoubleClick += delegate(object sender, MouseButtonEventArgs e)
            {
                if (ItemsControl.ContainerFromElement(list, e.OriginalSource as DependencyObject) is ListBoxItem)
                    EditSelected();
            };
            list.KeyDown += delegate(object sender, KeyEventArgs e)
            {
                if (e.Key == Key.Enter) { e.Handled = true; EditSelected(); }
            };
            search.TextChanged += delegate { FiltersChanged(); };
            foreach (var option in new[] { groups, states, sort })
                option.SelectionChanged += delegate { FiltersChanged(); };
            analysisGroup.SelectionChanged += delegate { RefreshAnalysis(); };
            subject.SelectionChanged += delegate { RefreshAnalysis(); };
            w.PreviewKeyDown += Shortcuts;
            ConfigureWindow();
            if (workspace.Demo)
            {
                w.Text("ModeLabel").Text = "演示模式";
                w.Get<System.Windows.Shapes.Ellipse>("ModeDot").Fill = Ui.Color("#E1A331");
            }
            w.Text("SaveState").Text = workspace.Demo ? "演示数据  ·  关闭后本次修改将清空" : "本地名册  ·  修改自动保存";
            Notify("双击学生可编辑  ·  Ctrl+F 搜索  ·  Ctrl+N 新增");
            RefreshRoster();
            Navigate("Roster");
        }

        private void Shortcuts(object sender, KeyEventArgs e)
        {
            if (Keyboard.Modifiers == ModifierKeys.Control)
            {
                if (e.Key == Key.F) { Navigate("Roster"); search.Focus(); search.SelectAll(); }
                else if (e.Key == Key.N) Edit(null);
                else if (e.Key == Key.Z && !(Keyboard.FocusedElement is TextBox)) MoveHistory(true);
                else if (e.Key == Key.Y && !(Keyboard.FocusedElement is TextBox)) MoveHistory(false);
                else return;
            }
            else if (Keyboard.Modifiers == ModifierKeys.None && visible == "Roster")
            {
                if (e.Key == Key.F2) EditSelected();
                else if (e.Key == Key.Escape && search.IsKeyboardFocused) search.Clear();
                else return;
            }
            else return;
            e.Handled = true;
        }

        private void Navigate(string target)
        {
            visible = target;
            foreach (var name in pages)
            {
                w.Get<FrameworkElement>(name + "Page").Visibility = Ui.Show(target == name);
                w.Btn("Nav" + name).Style = (Style)w.FindResource(target == name ? "Soft" : "Flat");
            }
            w.Text("PageTitle").Text = w.Btn("Nav" + target).Content.ToString();
            w.Text("PageHint").Text = target == "Roster" ? "管理学生资料与三科成绩" :
                target == "Analysis" ? "按班级和科目查看分布与排名" : "查看更改、撤销和重做";
            if (target == "Analysis") RefreshAnalysis();
            if (target == "History") RefreshHistory();
        }

        private void Notify(string text, bool error = false)
        {
            var target = w.Text("Message");
            target.Text = text;
            target.ToolTip = text;
            target.Foreground = (Brush)w.FindResource(error ? "Coral" : "Muted");
        }

        private void FiltersChanged()
        {
            if (refreshing) return;
            page = 0;
            RefreshRoster();
        }

        private void Reset(string select = null, string group = null, bool archived = false)
        {
            refreshing = true;
            search.Clear();
            groups.SelectedItem = group ?? "全部班级";
            sort.SelectedIndex = 0;
            states.SelectedItem = archived ? "已归档" : "全部状态";
            page = 0;
            RefreshRoster(select);
        }

        private void TurnPage(int change)
        {
            page += change;
            RefreshRoster();
        }

        private void RefreshRoster(string select = null)
        {
            refreshing = true;
            try
            {
                matches = data.Find(search.Text, (string)groups.SelectedItem, (string)states.SelectedItem,
                                    sort.SelectedIndex).ToList();
                int count = matches.Count;
                int pagesCount = (count + PageSize - 1) / PageSize;
                int wanted = matches.FindIndex(s => s.Id == select);
                if (wanted >= 0) page = wanted / PageSize;
                page = Math.Max(0, Math.Min(page, pagesCount - 1));
                int start = page * PageSize;
                list.ItemsSource = matches.Skip(start).Take(PageSize).Select(s => new RowView(s)).ToArray();
                if (count != 0)
                {
                    list.SelectedIndex = wanted >= 0 ? wanted - start : 0;
                    list.ScrollIntoView(list.SelectedItem);
                }
                w.Text("SearchHint").Visibility = Ui.Show(search.Text == "");
                w.Btn("ClearSearch").Visibility = Ui.Show(search.Text != "");
                w.Get<StackPanel>("EmptyRoster").Visibility = Ui.Show(count == 0);
                w.Text("PageRange").Text = count == 0 ? "共 0 名学生" :
                    String.Format("显示 {0}–{1}，共 {2} 名学生", start + 1, Math.Min(count, start + PageSize), count);
                w.Text("PageIndex").Text = (count == 0 ? 0 : page + 1) + " / " + pagesCount;
                w.Btn("PrevPage").IsEnabled = page > 0;
                w.Btn("NextPage").IsEnabled = page + 1 < pagesCount;
                var metrics = new Measures(matches);
                w.Text("ResultCount").Text = count.ToString();
                w.Text("ResultCountHint").Text = "在册 " + data.Rows.Count(s => !s.Archived) + " 人  ·  归档 " +
                    data.Rows.Count(s => s.Archived) + " 人";
                w.Text("RosterMean").Text = Measures.Format(metrics.Mean);
                w.Text("RosterMeanHint").Text = "成绩齐全 " + metrics.Count + " 人";
                w.Text("PassRate").Text = metrics.PassRate;
                w.Text("PassRateHint").Text = "全科及格 " + metrics.Passed + " 人";
                w.Text("ConcernCount").Text = (metrics.Count - metrics.Passed).ToString();
                w.Text("ConcernCountHint").Text = "另有 " + (count - metrics.Count) + " 人待录入";
                RefreshDetails();
                w.Btn("Undo").IsEnabled = data.CanUndo;
                w.Btn("Redo").IsEnabled = data.CanRedo;
            }
            finally { refreshing = false; }
        }

        private void RefreshDetails()
        {
            var row = list.SelectedItem as RowView;
            var pane = w.Get<ScrollViewer>("Profile");
            w.Get<DockPanel>("ProfilePanel").Visibility = Ui.Show(row != null);
            w.Get<StackPanel>("EmptyDetail").Visibility = Ui.Show(row == null);
            if (row == null) return;
            pane.ScrollToTop();
            w.Text("Initial").Text = row.Initial;
            w.Text("Initial").Foreground = Ui.Color(row.AvatarInk);
            w.Get<Border>("Avatar").Background = Ui.Color(row.AvatarBrush);
            w.Text("DetailName").Text = row.Name;
            w.Text("DetailName").ToolTip = row.Name;
            w.Text("DetailMeta").Text = row.Id + "  ·  " + row.Group;
            w.Text("DetailStatus").Text = row.Status;
            w.Text("DetailStatus").Foreground = Ui.Color(row.BadgeInk);
            w.Get<Border>("Badge").Background = Ui.Color(row.BadgeFill);
            w.Text("DetailMean").Text = row.Average;
            var points = new[] { row.Data.Chinese, row.Data.Math, row.Data.English };
            for (int i = 0; i < points.Length; i++)
            {
                w.Text("DetailScore" + i).Text = Ui.Point(points[i]);
                w.Text("DetailScore" + i).Foreground = (Brush)w.FindResource(points[i] < 60 ? "Coral" : "Ink");
                Ui.Bar(w.Get<Grid>("ScoreBar" + i), points[i] ?? 0, 100);
            }
            w.Text("DetailNote").Text = row.Data.Note.Length == 0 ? "暂无备注" : row.Data.Note;
            var star = w.Btn("ToggleStar");
            star.Content = row.Data.Starred ? "已标星" : "标星";
            star.Tag = row.Data.Starred ? "\uE735" : "\uE734";
            star.Foreground = row.Data.Starred ? Ui.Color("#A57413") : (Brush)w.FindResource("Muted");
            star.IsEnabled = !row.Data.Archived;
            w.Btn("EditStudent").Visibility = Ui.Show(!row.Data.Archived);
            LayoutActions();
            w.Btn("ArchiveStudent").Content = row.Data.Archived ? "恢复到名册" : "归档学生";
            w.Btn("ArchiveStudent").Style = (Style)w.FindResource(row.Data.Archived ? "Soft" : "Flat");
        }

        private void ToggleStar()
        {
            var row = Selected;
            if (row == null || row.Archived) return;
            string action = row.Starred ? "取消标星" : "标星";
            if (!TryCommit(() => data.Update(row.WithFlags(starred: !row.Starred), action))) return;
            RefreshRoster(row.Id);
            Notify(row.Name + "  ·  " + action);
        }

        private void Archive()
        {
            var row = Selected;
            if (row == null) return;
            if (!row.Archived)
            {
                Window dialog = Ui.Open("Confirm", w);
                dialog.Text("ConfirmBody").Text = row.Id + "  " + row.Name +
                    " 将离开在册名单和成绩分析。可在“已归档”筛选中恢复，或立即撤销。";
                dialog.Btn("ConfirmArchive").Click += delegate { dialog.Close(); ChangeArchive(row); };
                dialog.Present("CancelArchive");
                return;
            }
            ChangeArchive(row);
        }

        private void ChangeArchive(Student row)
        {
            var action = row.Archived ? "恢复学生" : "归档学生";
            if (!TryCommit(() => data.Update(row.WithFlags(archived: !row.Archived), action))) return;
            if (row.Archived) Reset(row.Id);
            else RefreshRoster();
            Notify(action + "  ·  " + row.Name);
        }

        private void MoveHistory(bool undo)
        {
            if (undo ? !data.CanUndo : !data.CanRedo) return;
            string id = null;
            if (!TryCommit(() => id = data.MoveHistory(undo))) return;
            var entry = data.Rows.FirstOrDefault(s => s.Id == id);
            Reset(id, null, entry != null && entry.Archived);
            Navigate(visible);
            Notify((undo ? "已撤销" : "已重做") + "  ·  " + data.Activities.First().Description);
        }

        private bool TryCommit(Action action, TextBlock error = null)
        {
            try
            {
                action();
                return true;
            }
            catch (Exception ex)
            {
                if (!(ex is IOException || ex is UnauthorizedAccessException || ex is ArgumentException)) throw;
                string reason = ex is ArgumentException ? ex.Message : "保存失败，请检查目录权限和剩余空间。";
                if (error == null) Notify(reason, true);
                else { error.Foreground = (Brush)w.FindResource("Coral"); error.Text = reason; }
                return false;
            }
        }

        private void RefreshHistory()
        {
            var rows = data.Activities.ToArray();
            w.Text("HistoryCount").Text = "共 " + rows.Length + " 条记录";
            w.Get<ItemsControl>("HistoryItems").ItemsSource = rows;
            w.Text("EmptyHistory").Visibility = Ui.Show(rows.Length == 0);
        }
    }
}
